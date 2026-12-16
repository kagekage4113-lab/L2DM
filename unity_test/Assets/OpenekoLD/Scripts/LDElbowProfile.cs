using UnityEngine;

// Pose correctives for an unbroken arm in the same canonical coordinates as LDArmMeshMath.
// Precompute in rest space. Mirrored rigs use the same handed frame, not a second profile.
public sealed class LDElbowProfile
{
    struct Sample {
        public Vector2 radial, muscle;
        public float weightDelta, crease, tone, twist;
    }
    readonly Sample[] samples;
    readonly float[] posedX, posedY, blend;
    readonly float restAngle;
    readonly Vector2 outDir;
    readonly Color32[] colors;
    public Color32[] Colors => colors;
    static float Bell(float t) => Mathf.Exp(-t*t);
    static float Ramp(float a,float b,float x) => Mathf.SmoothStep(0f,1f,Mathf.InverseLerp(a,b,x));

    public LDElbowProfile(float[] x,float[] y,float[] we,Vector2 s,Vector2 e,Vector2 w,float radius)
    {
        int n=x.Length;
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
        for(int i=0;i<n;i++){
            var p=new Vector2(x[i],y[i])-e;
            float r=p.magnitude/radius,t=Vector2.Dot(p,axis)/radius,d=Vector2.Dot(p,outDir)/radius;
            float mask=1-Ramp(.55f,.83f,p.magnitude/Mathf.Min(a,b));
            float outside=Ramp(-.32f,.32f,d);
            float angle=Mathf.Atan2(t,Mathf.Abs(d)+.0001f);
            float tip=Bell((angle-.065f)/.33f);
            float rim=Ramp(.08f,.85f,r)*(1-Ramp(1.1f,2.45f,r));
            float side=Ramp(0,.8f,Mathf.Abs(d));
            float ridge=(.26f*tip-.115f)*outside*rim*side;
            float upperMass=Bell((t+1.43f)/.82f)*Ramp(.08f,.85f,-d);
            float foreMass=Bell((t-2.05f)/1.3f)*Ramp(.08f,.86f,-d);
            samples[i]=new Sample{
                radial=p*(ridge*mask),
                muscle=-outDir*radius*mask*(.12f*upperMass+.072f*foreMass),
                weightDelta=(Mathf.Lerp(inner[i],outer[i],outside)-we[i])*mask,
                crease=Bell((t-.17f)/.34f)*Ramp(-.18f,.72f,-d)*(1-Ramp(1.5f,2.5f,r)),
                tone=(.40f*upperMass+.21f*foreMass)*mask,
                twist=Bell((t-2.4f)/1.55f)*Ramp(0,.9f,t)*side*mask*radius
            };
        }
    }

    public void Evaluate(float[] x,float[] y,float[] we,float f,float strength,float tension,float twist,float shade)
    {
        float angle=restAngle-f*Mathf.Rad2Deg;
        float k=Mathf.Clamp01(strength)*Ramp(0,106,angle)*Ramp(0,20,-f*Mathf.Rad2Deg);
        float deep=Ramp(42,127,angle);
        // At full compression avoid pushing the two sides of the crease through each other.
        float room=1-.82f*Ramp(104,135,angle);
        for(int i=0;i<x.Length;i++){
            Sample v=samples[i];
            var dp=k*(v.radial+room*(v.muscle*(.5f+tension)+outDir*(twist*v.twist*.10f)));
            posedX[i]=x[i]+dp.x;posedY[i]=y[i]+dp.y;
            blend[i]=we[i]+k*v.weightDelta;
            float c=k*shade*(v.crease*(.50f+.5f*deep)+v.tone)*(.8f+.4f*tension);
            colors[i]=new Color32((byte)Mathf.RoundToInt(255-13*c),(byte)Mathf.RoundToInt(255-53*c),(byte)Mathf.RoundToInt(255-55*c),255);
        }
    }
    public void Apply(float[] ws,float[] ww,Vector2 s,Vector2 e,Vector2 w,float u,float f,float h,float[] px,float[] py){
        LDArmMeshMath.Deform(posedX,posedY,ws,blend,ww,s.x,s.y,e.x,e.y,w.x,w.y,u,f,h,px,py);
    }
}
