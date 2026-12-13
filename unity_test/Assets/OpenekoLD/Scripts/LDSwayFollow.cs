using UnityEngine;

namespace Openeko
{
    // 別の位置・サイズで切り抜かれた影やスカートの裏にも、本体と同じ変位を適用する。
    [DefaultExecutionOrder(10100)]
    [DisallowMultipleComponent, RequireComponent(typeof(SpriteRenderer))]
    public sealed class LDSwayFollow : MonoBehaviour
    {
        public SpriteRenderer source;
        SpriteRenderer target;
        OpenekoHair hair;
        OpenekoCloth cloth;
        LDMeshCloth meshCloth;
        SwaySpriteMesh mesh;

        void OnEnable()
        {
            target = GetComponent<SpriteRenderer>();
            if (!source) return;
            hair = source.GetComponent<OpenekoHair>();
            cloth = source.GetComponent<OpenekoCloth>();
            meshCloth = source.GetComponent<LDMeshCloth>();
        }

        void OnDisable() => Release();

        void Release()
        {
            mesh?.DestroyRenderer();
            mesh = null;
        }

        void LateUpdate()
        {
            SwaySpriteMesh driver = null;
            if (hair && hair.IsRunning) driver = hair.MeshInfo;
            if (cloth && cloth.enabled && cloth.IsRunning) driver = cloth.MeshInfo;
            if (meshCloth && meshCloth.enabled && meshCloth.IsRunning) driver = meshCloth.MeshInfo;
            if (!source || driver == null || !target.sprite)
            {
                Release();
                return;
            }

            if (mesh == null || mesh.BuiltSprite != target.sprite ||
                mesh.rows != driver.rows || mesh.cols != driver.cols)
            {
                mesh?.DestroyRenderer();
                mesh = new SwaySpriteMesh();
                mesh.Analyze(target.sprite, target.flipX, target.flipY, driver.cols, driver.rows,
                             SwayRootSide.Top, false, .1f);
                mesh.CreateRenderer(target);
            }
            mesh.SyncRenderer();
            Matrix4x4 toSource = source.transform.worldToLocalMatrix * transform.localToWorldMatrix;
            Matrix4x4 toTarget = toSource.inverse;
            for (int i = 0; i < mesh.rest.Length; i++)
            {
                Vector3 p = toSource.MultiplyPoint3x4(mesh.rest[i]);
                mesh.deformed[i] = mesh.rest[i] + toTarget.MultiplyVector(driver.DisplacementAt(p));
            }
            mesh.ApplyDeformed();
        }
    }
}
