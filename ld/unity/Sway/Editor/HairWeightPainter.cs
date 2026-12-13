using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Openeko.SwayEditor
{
    public sealed class HairWeightPainter : EditorWindow
    {
        [SerializeField] OpenekoHair hair;
        [SerializeField] float radius = 46f, strength = 1f, weight = .25f, falloff = .55f;
        [SerializeField] bool erase;
        Material material;
        Texture2D mask;
        Tool savedTool;
        bool ownsTools;
        Mesh overlay;
        Color[] colors;
        Vector2[] points;
        SwaySpriteMesh previousMesh;
        int control, undoGroup = -1;
        Vector2 last;

        public static void Open(OpenekoHair target)
        {
            var window = GetWindow<HairWeightPainter>(true, "髪のウェイト", true);
            window.minSize = new Vector2(350, 338);
            window.Finish();
            window.hair = target;
            window.TakeTools();
            Selection.activeGameObject = target.gameObject;
            window.Show();
            var scene = SceneView.lastActiveSceneView;
            if (!scene) scene = GetWindow<SceneView>();
            scene.Show();
            scene.Frame(target.GetComponent<SpriteRenderer>().bounds, false);
            scene.Focus();
            SceneView.RepaintAll();
        }

        void TakeTools()
        {
            if (ownsTools) return;
            savedTool = Tools.current;
            Tools.current = Tool.None;
            ownsTools = true;
        }

        void OnEnable()
        {
            if (hair) TakeTools();
            SceneView.duringSceneGui += DrawScene;
            Undo.undoRedoPerformed += Refresh;
        }

        void OnDisable()
        {
            SceneView.duringSceneGui -= DrawScene;
            Undo.undoRedoPerformed -= Refresh;
            Finish();
            if (ownsTools && Tools.current == Tool.None) Tools.current = savedTool;
            ownsTools = false;
            if (mask) DestroyImmediate(mask);
            if (overlay) DestroyImmediate(overlay);
            if (material) DestroyImmediate(material);
            SceneView.RepaintAll();
        }

        void Refresh()
        {
            SceneView.RepaintAll();
            Repaint();
        }

        void OnGUI()
        {
            if (!hair)
            {
                EditorGUILayout.HelpBox("調整パネルで塗りたい髪の「塗る」を押してください。", MessageType.Info);
                return;
            }
            if (Selection.activeGameObject != hair.gameObject || Tools.current != Tool.None)
            {
                if (GUILayout.Button(hair.name + " の塗装に戻る"))
                {
                    ownsTools = ownsTools && Tools.current == Tool.None;
                    Open(hair);
                }
                if (GUILayout.Button("閉じる")) Close();
                return;
            }
            EditorGUILayout.LabelField(hair.name, EditorStyles.boldLabel);
            EditorGUILayout.HelpBox("Scene で左ドラッグ。Shift で自動に戻す。白い根元は固定範囲です。Ctrl+Z で一筆戻せます。", MessageType.Info);
            erase = GUILayout.Toolbar(erase ? 1 : 0, new[] { "塗る", "自動に戻す" }) == 1;
            using (new EditorGUI.DisabledScope(erase))
            {
                weight = EditorGUILayout.Slider("ウェイト", weight, 0f, 1f);
                EditorGUILayout.BeginHorizontal();
                if (GUILayout.Button("固定 0")) weight = 0f;
                if (GUILayout.Button("中間 0.5")) weight = .5f;
                if (GUILayout.Button("柔らかい 1")) weight = 1f;
                EditorGUILayout.EndHorizontal();
            }
            radius = EditorGUILayout.Slider("半径 (画面上)", radius, 5f, 220f);
            strength = EditorGUILayout.Slider("濃さ", strength, .01f, 1f);
            falloff = EditorGUILayout.Slider("縁のぼかし", falloff, 0f, 1f);
            EditorGUILayout.LabelField("白  固定　　青  硬い　→　赤  柔らかい");
            EditorGUILayout.LabelField($"網 {hair.Active.gridColumns} × {hair.Active.gridRows}　　この髪だけに保存");
            if (Application.isPlaying)
            {
                bool keep = OpenekoSwayPlayKeep.Enabled;
                bool next = EditorGUILayout.ToggleLeft("Play中の変更を、止めたあとも残す", keep);
                if (next != keep) OpenekoSwayPlayKeep.Enabled = next;
            }
            if (GUILayout.Button("この髪をすべて自動に戻す") && hair.weights.HasPaint)
            {
                Undo.RecordObject(hair, "髪のウェイトを自動に戻す");
                hair.weights.Clear();
                Changed();
            }
            if (GUILayout.Button("塗り終える", GUILayout.Height(26f))) Close();
            if (GUI.changed) SceneView.RepaintAll();
        }

        void Changed()
        {
            EditorUtility.SetDirty(hair);
            if (!Application.isPlaying)
            {
                PrefabUtility.RecordPrefabInstancePropertyModifications(hair);
                if (hair.gameObject.scene.IsValid()) EditorSceneManager.MarkSceneDirty(hair.gameObject.scene);
            }
            SceneView.RepaintAll();
        }

        void Finish()
        {
            if (undoGroup >= 0)
            {
                Undo.CollapseUndoOperations(undoGroup);
                undoGroup = -1;
            }
            if (control != 0 && GUIUtility.hotControl == control) GUIUtility.hotControl = 0;
            control = 0;
        }

        internal static void Stroke(OpenekoHair h, SwaySpriteMesh mesh, Vector2[] screen,
                                    Vector2 from, Vector2 to, float size, float value,
                                    float opacity, float blur, bool restore)
        {
            var delta = to - from;
            float lengthSq = delta.sqrMagnitude;
            for (int i = 0; i < screen.Length; i++)
            {
                float t = lengthSq > 0f ? Mathf.Clamp01(Vector2.Dot(screen[i] - from, delta) / lengthSq) : 0f;
                float distance = (screen[i] - from - delta * t).magnitude / size;
                if (distance >= 1f || (!restore && h.Active.Mobility(mesh.along[i]) <= 0f)) continue;
                float fade = blur > 0f ? Mathf.SmoothStep(0f, 1f, (1f - distance) / blur) : 1f;
                h.weights.Brush(mesh, i, value, opacity * fade, restore);
            }
        }

        void DrawScene(SceneView view)
        {
            if (!hair || !hair.gameObject.activeInHierarchy || Selection.activeGameObject != hair.gameObject)
            {
                Finish();
                return;
            }
            var sprite = hair.GetComponent<SpriteRenderer>();
            if (!sprite || !sprite.sprite) return;
            var s = hair.Active;
            var mesh = hair.IsRunning ? hair.MeshInfo : SwayGizmos.Preview(sprite, s, s.gridColumns, s.gridRows, s.StructureKey());
            if (mesh == null) return;
            var e = Event.current;
            int id = GUIUtility.GetControlID("LDHairWeight".GetHashCode(), FocusType.Passive);
            if (e.type == EventType.KeyDown && e.keyCode == KeyCode.Escape)
            {
                e.Use();
                Close();
                return;
            }
            if (e.type == EventType.MouseUp && control != 0)
            {
                Finish();
                e.Use();
                return;
            }
            if (e.alt || Tools.current != Tool.None) return;
            if (e.type == EventType.Layout) HandleUtility.AddDefaultControl(id);
            if (e.type == EventType.MouseMove) view.Repaint();
            if (e.type != EventType.Repaint && e.type != EventType.MouseDown && e.type != EventType.MouseDrag) return;
            Vector3[] vertices = hair.IsRunning ? mesh.deformed : mesh.rest;
            if (points == null || points.Length != vertices.Length) points = new Vector2[vertices.Length];
            for (int i = 0; i < points.Length; i++)
                points[i] = HandleUtility.WorldToGUIPoint(hair.transform.TransformPoint(vertices[i]));
            if (e.type == EventType.Repaint)
            {
                DrawOverlay(sprite, mesh, vertices);
                Handles.BeginGUI();
                Color old = Handles.color;
                Handles.color = erase || e.shift ? Color.white : SwayGizmos.SoftColor(weight);
                Handles.DrawWireDisc(e.mousePosition, Vector3.forward, radius, 2f);
                Handles.DrawWireDisc(e.mousePosition, Vector3.forward, radius * (1f - falloff));
                Handles.color = old;
                Handles.EndGUI();
                return;
            }
            if (e.button != 0) return;
            if (e.type == EventType.MouseDown)
            {
                if (GUIUtility.hotControl != 0) return;
                GUIUtility.hotControl = control = id;
                Undo.IncrementCurrentGroup();
                undoGroup = Undo.GetCurrentGroup();
                Undo.SetCurrentGroupName("髪のウェイトを塗る");
                last = e.mousePosition;
            }
            if (control != id || GUIUtility.hotControl != id) return;
            Undo.RecordObject(hair, "髪のウェイトを塗る");
            Stroke(hair, mesh, points, last, e.mousePosition, radius, weight, strength, falloff, erase || e.shift);
            last = e.mousePosition;
            Changed();
            e.Use();
        }

        void DrawOverlay(SpriteRenderer sprite, SwaySpriteMesh mesh, Vector3[] vertices)
        {
            if (!material)
                material = new Material(Shader.Find("Sprites/Default")) { hideFlags = HideFlags.HideAndDontSave };
            if (!overlay) overlay = new Mesh { hideFlags = HideFlags.HideAndDontSave };
            if (previousMesh != mesh || colors == null)
            {
                previousMesh = mesh;
                colors = new Color[vertices.Length];
                var uv = new Vector2[vertices.Length];
                var rect = sprite.sprite.rect;
                var tex = sprite.sprite.texture;
                for (int j = 0; j <= mesh.rows; j++)
                    for (int i = 0; i <= mesh.cols; i++)
                        uv[mesh.Index(i,j)] = new Vector2((rect.x + rect.width * i / mesh.cols) / tex.width,
                                                          (rect.y + rect.height * j / mesh.rows) / tex.height);
                overlay.Clear();
                overlay.vertices = vertices;
                overlay.uv = uv;
                overlay.triangles = mesh.Triangles;
                // 髪色が黒でもウェイトを判別できるように透明度だけを使う。
                if (mask) DestroyImmediate(mask);
                if (tex.isReadable)
                {
                    var pixels = tex.GetPixels32();
                    for (int i = 0; i < pixels.Length; i++)
                        pixels[i] = new Color32(255, 255, 255, pixels[i].a);
                    mask = new Texture2D(tex.width, tex.height, TextureFormat.RGBA32, false)
                        { hideFlags = HideFlags.HideAndDontSave, wrapMode = TextureWrapMode.Clamp };
                    mask.SetPixels32(pixels);
                    mask.Apply(false, true);
                }
                material.mainTexture = mask ? mask : tex;
            }
            overlay.vertices = vertices;
            for (int i = 0; i < vertices.Length; i++)
            {
                float value = hair.VertexWeight(mesh, i);
                colors[i] = value <= 0f ? Color.white : SwayGizmos.SoftColor(value);
                colors[i].a = .87f;
            }
            overlay.colors = colors;
            if (material.SetPass(0)) Graphics.DrawMeshNow(overlay, hair.transform.localToWorldMatrix);
            var old = Handles.color;
            for (int i = 0; i < points.Length; i++)
            {
                Vector3 p = hair.transform.TransformPoint(vertices[i]);
                Handles.color = colors[i];
                Handles.DotHandleCap(0, p, Quaternion.identity, HandleUtility.GetHandleSize(p) * .045f, EventType.Repaint);
            }
            Handles.color = old;
        }
    }
}
