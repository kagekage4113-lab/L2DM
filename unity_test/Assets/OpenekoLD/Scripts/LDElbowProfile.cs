using UnityEngine;

// 肘の補正(切れ目の無い網目の腕用)。LDArmMeshMath と同じ「y 下向き」の座標で、基準姿勢のうちに頂点ごとの量を作っておく。
//   反転した腕も同じ向きの座標で計算する(2つ目の設定は作らない)。
//   外側の形(肘の外側の出っ張り・内側の逃がし・ふくらみ)、内側の影、細かい描き込み(ボタン・ベルト・袖口)への効きを別々に調整できる。
//   影の色は頂点のあたりの絵の色から作る(肌の色を決め打ちしない。白い布は灰色寄り、薄紫の布は濃い薄紫に暗くなる)。
//   補正の強さ 0 では元の LDArmMeshMath.Deform と同じ形・色になる。
//   肘側への引き込み: 上腕の内側を、肘に近いほど強く肘の方へ寄せて縮める(肩に向かうほど 0)。袖は特に肘へ引っ張られて見えるため。
//     袖か生腕かは自動では決めない(強さは数値で変える)。
public sealed class LDElbowProfile
{
    struct Sample {
        public Vector2 radial, muscle, pull;
        public float weightDelta, crease, tone, twist, pullCut;
    }
    readonly Sample[] samples;
    readonly float[] posedX, posedY, blend;
    readonly float restAngle;
    readonly Vector2 outDir;
    readonly Color32[] colors;
    readonly float[] detail, baseR, baseG, baseB;
    // 太さを保つ: 頂点ごとの所属(0 上腕・1 前腕・-1 使わない)、肘からの距離と横の位置(半径の倍)、帯ごとの元の太さ
    readonly int[] seg; readonly float[] segT, segD; readonly float[] restWidth;
    readonly float thickRadius, thickMax0, thickMax1; readonly Vector2 restUpper, restFore; readonly float innerSign0, innerSign1;
    float kThick;
    readonly float[] bandLo=new float[2*Bands], bandHi=new float[2*Bands], bandG=new float[2*Bands], bandC=new float[2*Bands];
    // 太さを保つの形: 帯の幅(半径の倍)と数、ThickFrom〜ThickTo(肘からの距離)で効き始める(肘のしわの所は内側が縮むので保たない)、
    //   ThickGrow: 太らせる上限(元の太さより太くはしない)、ThickEnd: 腕の長さに対してどこまで見るか
    const float BandW=.25f, ThickFrom=0f, ThickTo=1f, ThickGrow=.5f, ThickEnd=.8f; const int Bands=24, ThickSmooth=4;
    public Color32[] Colors => colors;
    // 影の色: 絵の色 c に対して 1 - 強さ×Clamp01(ShadeGain×(ShadeFloor + 1 - c))。肌の色では今までの赤みのある影とほぼ同じになる。
    const float ShadeGain = 1.5f, ShadeFloor = .03f;
    // 肘側への引き込みの形(長さは肘の太さの半分の倍)
    //   PullPeak: 一番強い所の肘からの距離、PullReach: 0 になる遠さの上限、PullAlong: 肘の方へ寄せる量、PullIn: 内側の縁を寄せる量、
    //   PullCut: 肩寄りの所で肘の回転に付いていく割合を減らす量(上腕の中ほどが一様に寄るのを抑える)、PullCutFrom/To: 減らし始め・減らし切る距離
    const float PullPeak=.8f, PullReach=3f, PullAlong=.20f, PullIn=.24f, PullCut=.55f, PullCutFrom=.6f, PullCutTo=2f;
    static float Bell(float t) => Mathf.Exp(-t*t);
    static float Ramp(float a,float b,float x) => Mathf.SmoothStep(0f,1f,Mathf.InverseLerp(a,b,x));

    // shoulderWeight: 肩の回転に付いていく重み(LDArmMesh の ws)。肩の伸び縮みの所では補正を弱め、肩と肘の伸び縮みが重なって三角形が裏返るのを防ぐ。
    // detail: 頂点ごとの細かい描き込みの量(0〜1、null なら 0)。colR/colG/colB: 頂点のあたりの絵の色(0〜1、null なら肌に近い色として今までの影)
    public LDElbowProfile(float[] x,float[] y,float[] we,Vector2 s,Vector2 e,Vector2 w,float radius,
        float[] detail=null,float[] colR=null,float[] colG=null,float[] colB=null,float[] shoulderWeight=null)
    {
        int n=x.Length;
        this.detail=detail; baseR=colR; baseG=colG; baseB=colB;
        samples=new Sample[n];posedX=new float[n];posedY=new float[n];blend=new float[n];colors=new Color32[n];
        Vector2 upper=(e-s).normalized,fore=(w-e).normalized;
        Vector2 axis=(upper+fore).normalized;
        outDir=new Vector2(-axis.y,axis.x);
        restAngle=-Vector2.SignedAngle(upper,fore);
        float a=(e-s).magnitude, b=(w-e).magnitude;
        radius=Mathf.Clamp(radius,.06f*Mathf.Min(a,b),.20f*Mathf.Min(a,b));
        // Narrow the bend along the outside. Preserve an angular interval on the inside
        // even in deep flexion. Neither pivot nor the wrist seam is displaced.
        var outer=LDArmMeshMath.Weights(x,y,e.x,e.y,-upper.x,-upper.y,fore.x,fore.y,32*Mathf.Deg2Rad,1.85f*radius,1.60f*radius);
        var inner=LDArmMeshMath.Weights(x,y,e.x,e.y,-upper.x,-upper.y,fore.x,fore.y,8*Mathf.Deg2Rad,3.35f*radius,1.45f*radius);
        // 上腕の内側(肘が曲がってくる側)の向き
        Vector2 nin=new Vector2(-upper.y,upper.x); if(Vector2.Dot(nin,-outDir)<0) nin=-nin;
        float reachUp=Mathf.Clamp(.45f*a/radius,1.2f,PullReach);
        // 太さを保つための帯(上腕と前腕、肘から .25 半径ごと)
        seg=new int[n];segT=new float[n];segD=new float[n];restWidth=new float[2*Bands];
        thickRadius=radius; restUpper=-upper; restFore=fore;
        // 内側(曲げた時に上腕と前腕が向き合う側)が、帯の横の位置で + と - のどちらか
        {Vector2 inn=new Vector2(-upper.y,upper.x); if(Vector2.Dot(inn,-outDir)<0) inn=-inn;
         innerSign0=Mathf.Sign(-upper.x*inn.y+upper.y*inn.x); innerSign1=Mathf.Sign(fore.x*inn.y-fore.y*inn.x);}
        thickMax0=Mathf.Min(Bands*BandW,ThickEnd*a/radius); thickMax1=Mathf.Min(Bands*BandW,ThickEnd*b/radius);
        for(int k=0;k<2*Bands;k++){bandLo[k]=float.PositiveInfinity;bandHi[k]=float.NegativeInfinity;}
        for(int i=0;i<n;i++){
            var p=new Vector2(x[i],y[i])-e;
            float tu0=Vector2.Dot(p,-upper), tf0=Vector2.Dot(p,fore);
            int sg=tu0>=tf0?0:1; Vector2 ax=sg==0?-upper:fore;
            float tt=Vector2.Dot(p,ax)/radius, dd=(ax.x*p.y-ax.y*p.x)/radius;
            int bi=Mathf.FloorToInt(tt/BandW);
            if(tt<0||bi>=Bands||tt>(sg==0?thickMax0:thickMax1)){seg[i]=-1;continue;}
            seg[i]=sg;segT[i]=tt;segD[i]=dd; int k2=sg*Bands+bi;
            bandLo[k2]=Mathf.Min(bandLo[k2],dd);bandHi[k2]=Mathf.Max(bandHi[k2],dd);
        }
        for(int k=0;k<2*Bands;k++) restWidth[k]=bandHi[k]>bandLo[k]?bandHi[k]-bandLo[k]:0f;
        for(int i=0;i<n;i++){
            var p=new Vector2(x[i],y[i])-e;
            float r=p.magnitude/radius,t=Vector2.Dot(p,axis)/radius,d=Vector2.Dot(p,outDir)/radius;
            float mask=1-Ramp(.55f,.83f,p.magnitude/Mathf.Min(a,b));
            if(shoulderWeight!=null) mask*=Mathf.Clamp01(shoulderWeight[i]);
            float outside=Ramp(-.32f,.32f,d);
            float angle=Mathf.Atan2(t,Mathf.Abs(d)+.0001f);
            float tip=Bell((angle-.065f)/.33f);
            float rim=Ramp(.08f,.85f,r)*(1-Ramp(1.1f,2.45f,r));
            float side=Ramp(0,.8f,Mathf.Abs(d));
            float ridge=(.26f*tip-.115f)*outside*rim*side;
            float upperMass=Bell((t+1.43f)/.82f)*Ramp(.08f,.85f,-d);
            float foreMass=Bell((t-2.05f)/1.3f)*Ramp(.08f,.86f,-d);
            // 肘からの上腕に沿った距離(半径の倍)と、内側への位置
            float tu=Vector2.Dot(p,-upper)/radius, di=Vector2.Dot(p,nin)/radius;
            float near=Ramp(.25f,PullPeak,tu)*(1-Ramp(PullPeak,reachUp,tu));
            float innerSide=Ramp(-.7f,.6f,di);
            float pullMask=near*innerSide*mask;
            samples[i]=new Sample{
                pull=radius*pullMask*(PullAlong*upper-PullIn*nin),
                pullCut=-PullCut*Ramp(PullCutFrom,PullCutTo,tu)*innerSide*Mathf.Clamp01(shoulderWeight!=null?shoulderWeight[i]:1f),
                radial=p*(ridge*mask),
                muscle=-outDir*radius*mask*(.12f*upperMass+.072f*foreMass),
                weightDelta=(Mathf.Lerp(inner[i],outer[i],outside)-we[i])*mask,
                crease=Bell((t-.17f)/.34f)*Ramp(-.18f,.72f,-d)*(1-Ramp(1.5f,2.5f,r)),
                tone=(.40f*upperMass+.21f*foreMass)*mask,
                twist=Bell((t-2.4f)/1.55f)*Ramp(0,.9f,t)*side*mask*radius
            };
        }
    }

    // f: 肘の回転(ラジアン、LDArmMeshMath と同じ向き)、strength: 補正の強さ(0 で補正なし)、outline: 外側の形の強さ、
    // tension: 張り、twist: ひねり、shade: 内側の影、ornament: 細かい描き込みへの効き(1 で他と同じ、0 で描き込みは動かさない)
    // pull: 肘側への引き込み(0 で今まで通り)
    public void Evaluate(float[] x,float[] y,float[] we,float f,float strength,float outline,float tension,float twist,float shade,float ornament)
        =>Evaluate(x,y,we,f,strength,outline,tension,twist,shade,ornament,0f);
    public void Evaluate(float[] x,float[] y,float[] we,float f,float strength,float outline,float tension,float twist,float shade,float ornament,float pull)
        =>Evaluate(x,y,we,f,strength,outline,tension,twist,shade,ornament,pull,0f);
    // thick: 太さを保つ(0 で今まで通り、1 で曲げた時に細くなった所を元の太さまで戻す)。外側の形が 0 なら効かない
    public void Evaluate(float[] x,float[] y,float[] we,float f,float strength,float outline,float tension,float twist,float shade,float ornament,float pull,float thick)
    {
        float angle=restAngle-f*Mathf.Rad2Deg;
        float k=Mathf.Clamp01(strength)*Ramp(0,106,angle)*Ramp(0,20,-f*Mathf.Rad2Deg);
        float deep=Ramp(42,127,angle);
        // At full compression avoid pushing the two sides of the crease through each other.
        float room=1-.82f*Ramp(104,135,angle);
        float kp=k*Mathf.Clamp01(pull)*(1-.35f*Ramp(110,135,angle));
        kThick=k*Mathf.Clamp01(outline)*Mathf.Clamp01(thick);
        for(int i=0;i<x.Length;i++){
            Sample v=samples[i];
            float keep=detail==null?1f:Mathf.Lerp(1f,Mathf.Clamp01(ornament),detail[i]);
            float ko=k*keep*Mathf.Max(0f,outline);
            var dp=ko*(v.radial+room*(v.muscle*(.5f+tension)+outDir*(twist*v.twist*.10f)))+(kp*keep)*v.pull;
            posedX[i]=x[i]+dp.x;posedY[i]=y[i]+dp.y;
            blend[i]=(we[i]+ko*v.weightDelta)*(1f+kp*keep*v.pullCut);
            float c=k*keep*shade*(v.crease*(.50f+.5f*deep)+v.tone)*(.8f+.4f*tension);
            if(baseR==null)
                colors[i]=new Color32((byte)Mathf.RoundToInt(255-13*c),(byte)Mathf.RoundToInt(255-53*c),(byte)Mathf.RoundToInt(255-55*c),255);
            else
                colors[i]=new Color32(Dark(c,baseR[i]),Dark(c,baseG[i]),Dark(c,baseB[i]),255);
        }
    }
    static byte Dark(float c,float col)=>(byte)Mathf.RoundToInt(255f*(1f-c*Mathf.Clamp01(ShadeGain*(ShadeFloor+1f-col))));
    // 今までの呼び方(外側の形 1、描き込みにも同じだけ効かせる)
    public void Evaluate(float[] x,float[] y,float[] we,float f,float strength,float tension,float twist,float shade)
        =>Evaluate(x,y,we,f,strength,1f,tension,twist,shade,1f);
    public void Apply(float[] ws,float[] ww,Vector2 s,Vector2 e,Vector2 w,float u,float f,float h,float[] px,float[] py){
        LDArmMeshMath.Deform(posedX,posedY,ws,blend,ww,s.x,s.y,e.x,e.y,w.x,w.y,u,f,h,px,py);
        if(kThick>0f) KeepThickness(s,e,u,f,px,py);
    }

    // 曲げた後の上腕・前腕を、帯ごとに元の太さと比べ、細くなった所を外側へ広げて戻す(内側の縁・長さ・角度・肩と手首は変えない)
    void KeepThickness(Vector2 s,Vector2 e,float u,float f,float[] px,float[] py){
        float cu=Mathf.Cos(u),su=Mathf.Sin(u),cf=Mathf.Cos(u+f),sf=Mathf.Sin(u+f);
        var de=e-s; var E=s+new Vector2(cu*de.x-su*de.y,su*de.x+cu*de.y);
        var A0=new Vector2(cu*restUpper.x-su*restUpper.y,su*restUpper.x+cu*restUpper.y);
        var A1=new Vector2(cf*restFore.x-sf*restFore.y,sf*restFore.x+cf*restFore.y);
        for(int k=0;k<2*Bands;k++){bandLo[k]=float.PositiveInfinity;bandHi[k]=float.NegativeInfinity;}
        int n=px.Length; float inv=1f/thickRadius;
        for(int i=0;i<n;i++){ int sg=seg[i]; if(sg<0) continue;
            var ax=sg==0?A0:A1; float dx=px[i]-E.x,dy=py[i]-E.y; float dd=(ax.x*dy-ax.y*dx)*inv;
            int k=sg*Bands+Mathf.Min(Bands-1,Mathf.FloorToInt(segT[i]/BandW));
            if(dd<bandLo[k])bandLo[k]=dd; if(dd>bandHi[k])bandHi[k]=dd; }
        for(int k=0;k<2*Bands;k++){
            float w1=bandHi[k]-bandLo[k];
            bandG[k]=(restWidth[k]>0f&&w1>1e-4f)?Mathf.Clamp(restWidth[k]/w1,1f,1f+ThickGrow):1f;
            // 内側の縁を動かさず、外側へ広げる(内側は向き合う腕とぶつかるので)
            bandC[k]=w1>0f?((k<Bands?innerSign0:innerSign1)>0f?bandHi[k]:bandLo[k]):0f; }
        for(int i=0;i<n;i++){ int sg=seg[i]; if(sg<0) continue;
            float t=segT[i], end=sg==0?thickMax0:thickMax1;
            float wgt=kThick*Ramp(ThickFrom,ThickTo,t)*(1-Ramp(.75f*end,end,t)); if(wgt<=0f) continue;
            // 隣の帯となめらかにつなぐ
            float fb=t/BandW-.5f; int b0=Mathf.Clamp(Mathf.FloorToInt(fb),0,Bands-1), b1=Mathf.Min(b0+1,Bands-1); float fr=Mathf.Clamp01(fb-b0);
            float g=Mathf.Lerp(Smooth(sg,b0),Smooth(sg,b1),fr), c=Mathf.Lerp(bandC[sg*Bands+b0],bandC[sg*Bands+b1],fr);
            var ax=sg==0?A0:A1; var nrm=new Vector2(-ax.y,ax.x);
            float dx=px[i]-E.x,dy=py[i]-E.y; float dd=(ax.x*dy-ax.y*dx)*inv;
            float move=(c+(dd-c)*(1f+wgt*(g-1f))-dd)*thickRadius;
            px[i]+=nrm.x*move; py[i]+=nrm.y*move; }
    }
    float Smooth(int sg,int b){
        // 帯ごとの差で輪郭が波打たないよう、前後 ThickSmooth 本の帯をならす(山形の重み)
        float sum=0,wsum=0; for(int j=b-ThickSmooth;j<=b+ThickSmooth;j++){ if(j<0||j>=Bands||bandHi[sg*Bands+j]<bandLo[sg*Bands+j]) continue; float wt=ThickSmooth+1-Mathf.Abs(j-b); sum+=wt*bandG[sg*Bands+j]; wsum+=wt; }
        return sum/wsum;
    }

    // 補正を付けた姿勢を px・py に作る。補正で三角形が裏返る(または潰れ切る)姿勢では、補正全体を裏返らない所まで弱める。
    //   tri: 三角形(null なら弱めない)。返り値: 実際に使った補正の割合(1 = そのまま)。
    //   基準: 元の面積に比べた比が MinArea 以上(補正なしで既にそれより小さい姿勢では、補正なしの値より小さくしない)。
    public const float MinArea=.005f;
    public float Pose(float[] x,float[] y,float[] we,float[] ws,float[] ww,int[] tri,Vector2 s,Vector2 e,Vector2 w,float u,float f,float h,
        float strength,float outline,float tension,float twist,float shade,float ornament,float[] px,float[] py)
        =>Pose(x,y,we,ws,ww,tri,s,e,w,u,f,h,strength,outline,tension,twist,shade,ornament,0f,px,py);
    public float Pose(float[] x,float[] y,float[] we,float[] ws,float[] ww,int[] tri,Vector2 s,Vector2 e,Vector2 w,float u,float f,float h,
        float strength,float outline,float tension,float twist,float shade,float ornament,float pull,float[] px,float[] py)
        =>Pose(x,y,we,ws,ww,tri,s,e,w,u,f,h,strength,outline,tension,twist,shade,ornament,pull,0f,px,py);
    public float Pose(float[] x,float[] y,float[] we,float[] ws,float[] ww,int[] tri,Vector2 s,Vector2 e,Vector2 w,float u,float f,float h,
        float strength,float outline,float tension,float twist,float shade,float ornament,float pull,float thick,float[] px,float[] py)
    {
        Evaluate(x,y,we,f,strength,outline,tension,twist,shade,ornament,pull,thick); Apply(ws,ww,s,e,w,u,f,h,px,py);
        if(tri==null||strength<=0f) return 1f;
        float m=MinRatio(x,y,tri,px,py); if(m>=MinArea) return 1f;
        Evaluate(x,y,we,f,0f,outline,tension,twist,shade,ornament,pull,thick); Apply(ws,ww,s,e,w,u,f,h,px,py);
        float need=Mathf.Min(MinArea,MinRatio(x,y,tri,px,py));
        float lo=0f,hi=1f;
        for(int it=0;it<7;it++){
            float mid=(lo+hi)*.5f;
            Evaluate(x,y,we,f,strength*mid,outline,tension,twist,shade,ornament,pull,thick); Apply(ws,ww,s,e,w,u,f,h,px,py);
            if(MinRatio(x,y,tri,px,py)>=need) lo=mid; else hi=mid;
        }
        Evaluate(x,y,we,f,strength*lo,outline,tension,twist,shade,ornament,pull,thick); Apply(ws,ww,s,e,w,u,f,h,px,py);
        return lo;
    }
    static float MinRatio(float[] x,float[] y,int[] tri,float[] px,float[] py){
        float min=float.PositiveInfinity;
        for(int i=0;i<tri.Length;i+=3){
            int a=tri[i],b=tri[i+1],c=tri[i+2];
            float o=(x[b]-x[a])*(y[c]-y[a])-(x[c]-x[a])*(y[b]-y[a]); if(o==0f) continue;
            float r=((px[b]-px[a])*(py[c]-py[a])-(px[c]-px[a])*(py[b]-py[a]))/o;
            if(r<min) min=r;
        }
        return min;
    }
}
