// 顔の向きの差し込み口。全身リグ(LDRigPlayer)は、解きが決めた顔の向き(度)をここへ渡すだけで、顔の絵は動かさない。
//   今: OpenekoHeadTurn(奥行きごとに部品をずらす擬似の横向き、15 度まで)へ渡す。
//   向き別の絵で回す部品(LDFaceTurn)が同じアバターの中に付いていれば、そちらの「左右の向き・上下の向き」へ渡す(OpenekoHeadTurn とは同時に使わない)。
//   ほかの部品へ渡したい時は、その部品に ILDRigFaceTurn を付ける(一番先に使う)。
using UnityEngine;
using OpenekoLD;

namespace Openeko
{
    /// <summary>顔の向きを受け取る部品。角度は度。yaw: 画面の右を向くのが正、pitch: 下を向くのが正。</summary>
    public interface ILDRigFaceTurn
    {
        /// <summary>毎フレーム(実行順 180)呼ばれる。傾き(首をかしげる)は頭の骨が動かすので、ここには来ない。</summary>
        void SetFaceAngle(float yaw, float pitch);
        /// <summary>全身リグを切った時に1回呼ばれる。自分で変えた物を元へ戻す。</summary>
        void ReleaseFace();
    }

    /// <summary>向き別の絵が無い時の受け手: 今の OpenekoHeadTurn の「向き」へ渡す。無いキャラでは何もしない。</summary>
    public sealed class LDRigHeadTurnFace : ILDRigFaceTurn
    {
        /// <summary>OpenekoHeadTurn の「向き」1 に当たる角度(度)。</summary>
        public const float FullTurnDegrees = 15f;
        readonly OpenekoHeadTurn turn; readonly float before; float given;

        public LDRigHeadTurnFace(OpenekoHeadTurn turn) { this.turn = turn; before = turn != null ? turn.向き : 0f; given = before; }

        public void SetFaceAngle(float yaw, float pitch)
        {
            if (turn == null) return;
            float want = before + yaw / FullTurnDegrees;
            if (want == given) return;               // 解きが動かしていない間は、Inspector で触った値を上書きしない
            turn.向き = Mathf.Clamp(want, -1f, 1f); given = want;
        }
        public void ReleaseFace() { if (turn != null) turn.向き = before; }
    }

    /// <summary>向き別の絵で回す LDFaceTurn の受け手。angleX: 右が正、angleY: 上が正(度)。範囲で止める・なめらかに向くのは LDFaceTurn の側。</summary>
    public sealed class LDRigFaceTurnFace : ILDRigFaceTurn
    {
        readonly LDFaceTurn turn; readonly float x0, y0; float gx, gy;

        public LDRigFaceTurnFace(LDFaceTurn turn) { this.turn = turn; gx = x0 = turn.angleX; gy = y0 = turn.angleY; }
        public void SetFaceAngle(float yaw, float pitch)
        {
            if (turn == null) return; float x = x0 + yaw, y = y0 - pitch;
            if (x != gx) turn.angleX = gx = x; if (y != gy) turn.angleY = gy = y;      // 動かしていない間は、Inspector で触った値を上書きしない
        }
        public void ReleaseFace() { if (turn == null) return; turn.angleX = x0; turn.angleY = y0; }
    }

    public static class LDRigFaceHook
    {
        /// <summary>アバターの中から顔の向きの受け手を探す。ILDRigFaceTurn、LDFaceTurn、OpenekoHeadTurn の順。</summary>
        public static ILDRigFaceTurn Find(Component avatar)
        {
            foreach (var m in avatar.GetComponentsInChildren<MonoBehaviour>(true)) if (m != null && m.enabled && m is ILDRigFaceTurn) return (ILDRigFaceTurn)m;
            var ft = avatar.GetComponentInChildren<LDFaceTurn>(true); if (ft != null && ft.enabled && ft.json != null) return new LDRigFaceTurnFace(ft);
            return new LDRigHeadTurnFace(avatar.GetComponentInChildren<OpenekoHeadTurn>(true));
        }
    }
}
