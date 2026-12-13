using UnityEngine;
using Openeko;

// 肘より先の袖と手は同じ回転。上腕の柔らかさは体のメッシュ側で扱う。
[DefaultExecutionOrder(180)]
public sealed class LDForearm : MonoBehaviour
{
    const float DefaultDegrees = 6f;
    const float DefaultNoise = .3f;
    const float DefaultFollow = 1f;

    [Tooltip("呼吸で肘から先が開く角度。0で呼吸の揺れを止め、負の値で向きを反転します。")]
    [LDLabel("呼吸の振れ幅（度）", -6f, 6f)] public float breathDegrees = DefaultDegrees;
    [Tooltip("呼吸ごとに振れ幅をゆっくり変えます。0で一定になります。")]
    [LDLabel("呼吸のばらつき", 0f, .3f)] public float breathNoise = DefaultNoise;
    [Tooltip("体の傾きに対して前腕が遅れて動く強さ。")]
    [LDLabel("体の傾きへの追従", 0f, 1f)] public float leanFollow = DefaultFollow;
    [Tooltip("呼吸と手動操作に共通の回転上限。袖のつなぎ目が気になる場合は下げてください。")]
    [LDLabel("角度の上限（度）", 0f, 6f)] public float limit = DefaultDegrees;
    [Tooltip("画面左は 1、画面右は -1。セットアップ時に自動設定します。")]
    [LDLabel("左右の向き", -1f, 1f)] public float side = 1f;
    [Tooltip("オンにすると前腕を下の角度で静止させます。")]
    [LDLabel("手動で角度を固定")] public bool manual;
    [LDLabel("手動の角度（度）", -6f, 6f)] public float angleDegrees;

    [ContextMenu("肘の揺れを標準に戻す")]
    void RestoreBreathing()
    {
#if UNITY_EDITOR
        UnityEditor.Undo.RecordObject(this, "肘の揺れを標準に戻す");
#endif
        breathDegrees = limit = DefaultDegrees;
        breathNoise = DefaultNoise;
        leanFollow = DefaultFollow;
        manual = false;
        angleDegrees = 0f;
#if UNITY_EDITOR
        UnityEditor.PrefabUtility.RecordPrefabInstancePropertyModifications(this);
        UnityEditor.EditorUtility.SetDirty(this);
#endif
    }

    OpenekoMotion motion;
    Quaternion rest;
    float parentZ, angle, speed;

    void OnEnable()
    {
        motion = GetComponentInParent<OpenekoMotion>();
        rest = transform.localRotation;
        parentZ = transform.parent ? transform.parent.eulerAngles.z : 0f;
        angle = speed = 0f;
    }

    void LateUpdate()
    {
        float maxAngle = Mathf.Clamp(limit, 0f, 6f);
        if (manual) { angle = angleDegrees; speed = 0f; }
        else
        {
            // 体と同じ時刻・同じ周期。毎フレーム乱数を振らず、振幅だけをゆっくり変える。
            float cycles = Time.time / Mathf.Max(.1f, motion ? motion.breathSeconds : 4f);
            float variation = Mathf.PerlinNoise(cycles * .83f, side > 0 ? 3.7f : 9.1f) * 2f - 1f;
            float gain = motion ? (motion.isActiveAndEnabled ? Mathf.Clamp(motion.breathLift / .012f, -1f, 1f) : 0f) : 1f;
            float opening = Mathf.Sin(cycles * 2f * Mathf.PI) * gain * breathDegrees * (1f + breathNoise * variation);
            float lean = transform.parent ? Mathf.DeltaAngle(parentZ, transform.parent.eulerAngles.z) : 0f;
            float target = -side * opening - Mathf.Clamp(lean * leanFollow, -.35f, .35f);
            angle = Mathf.SmoothDamp(angle, target, ref speed, .22f);
        }
        angle = Mathf.Clamp(angle, -maxAngle, maxAngle);
        transform.localRotation = rest * Quaternion.AngleAxis(angle, Vector3.forward);
    }

    void OnDisable() { transform.localRotation = rest; }
}

