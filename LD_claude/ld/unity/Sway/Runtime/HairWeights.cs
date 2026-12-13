using UnityEngine;

namespace Openeko
{
    // 画像のUV上に保持。x は重み×被覆率、y は被覆率。未塗装なら自動カーブがそのまま効く。
    [System.Serializable]
    public sealed class HairWeights
    {
        [SerializeField] int columns, rows;
        [SerializeField] Vector2[] paint;

        public bool HasPaint => columns > 0 && rows > 0 && paint != null &&
                                paint.Length == (columns + 1) * (rows + 1);

        Vector2 Sample(float u, float v)
        {
            if (!HasPaint) return Vector2.zero;
            float x = Mathf.Clamp01(u) * columns;
            float y = Mathf.Clamp01(v) * rows;
            int col = Mathf.Min((int)x, columns - 1);
            int row = Mathf.Min((int)y, rows - 1);
            int a = row * (columns + 1) + col;
            int b = a + columns + 1;
            return Vector2.Lerp(Vector2.Lerp(paint[a], paint[a + 1], x - col),
                                Vector2.Lerp(paint[b], paint[b + 1], x - col), y - row);
        }

        public float Evaluate(float u, float v, float automatic)
        {
            Vector2 sample = Sample(u, v);
            return Mathf.Clamp01(sample.x + (1f - sample.y) * automatic);
        }

        public float AtVertex(SwaySpriteMesh mesh, int index, float automatic)
        {
            if (!HasPaint) return automatic;
            if (columns == mesh.cols && rows == mesh.rows)
            {
                var sample = paint[index];
                return Mathf.Clamp01(sample.x + (1f - sample.y) * automatic);
            }
            int stride = mesh.cols + 1;
            return Evaluate((index % stride) / (float)mesh.cols, (index / stride) / (float)mesh.rows, automatic);
        }

#if UNITY_EDITOR
        public void Clear()
        {
            columns = rows = 0;
            paint = null;
        }

        public void Brush(SwaySpriteMesh mesh, int index, float value, float opacity, bool erase)
        {
            if (opacity <= 0f || (erase && !HasPaint)) return;
            if (!HasPaint || columns != mesh.cols || rows != mesh.rows)
            {
                var resized = new Vector2[mesh.rest.Length];
                if (HasPaint)
                    for (int y = 0; y <= mesh.rows; y++)
                        for (int x = 0; x <= mesh.cols; x++)
                            resized[mesh.Index(x,y)] = Sample(x / (float)mesh.cols, y / (float)mesh.rows);
                paint = resized;
                columns = mesh.cols;
                rows = mesh.rows;
            }
            var target = erase ? Vector2.zero : new Vector2(Mathf.Clamp01(value), 1f);
            paint[index] = Vector2.Lerp(paint[index], target, opacity);
        }
#endif
    }
}
