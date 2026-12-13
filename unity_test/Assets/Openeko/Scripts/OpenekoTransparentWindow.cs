// 配信用: ゲーム画面の背景を透明にして、キャラだけを OBS などに載せられるようにする(Windowsのビルドのみ。エディタでは何もしない)。
//   - 背景透過 / 枠なし / 常に手前 / ドラッグで移動(右ボタン) / F10で透過のオン・オフ
// 使うとき: ビルドしたあと、OBS の「ウィンドウキャプチャ」で「透過を許可(Allow Transparency)」を入れる。
// 大事な設定(Unity側): Edit > Project Settings > Player > Resolution and Presentation
//   「Use DXGI Flip Model Swapchain for D3D11」を、オフにする / Fullscreen Mode は「Windowed」にする。
using System;
using System.Runtime.InteropServices;
using UnityEngine;

namespace Openeko
{
    public class OpenekoTransparentWindow : MonoBehaviour
    {
        [Header("透過")]
        public bool transparent = true;               // 背景を透明にする
        public bool borderless = true;                // 窓の枠をなくす
        public bool alwaysOnTop = false;              // いつも一番手前に出す
        public Camera targetCamera;                   // 空なら Camera.main

        [Header("操作(ビルドしたときのみ)")]
        public bool dragWithRightMouse = true;        // 右ボタンを押したまま動かすと、窓が動く
        public KeyCode toggleKey = KeyCode.F10;       // 透過のオン・オフ

#if UNITY_STANDALONE_WIN && !UNITY_EDITOR
        [StructLayout(LayoutKind.Sequential)] struct Margins { public int l, r, t, b; }
        [DllImport("user32.dll")] static extern IntPtr GetActiveWindow();
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
        [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint f);
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, int w, int l);
        [DllImport("dwmapi.dll")] static extern int DwmExtendFrameIntoClientArea(IntPtr h, ref Margins m);

        const int GWL_STYLE = -16;
        const int WS_BORDER = 0x00800000, WS_CAPTION = 0x00C00000, WS_SYSMENU = 0x00080000, WS_THICKFRAME = 0x00040000;
        const uint SWP_NOSIZE = 1, SWP_NOMOVE = 2, SWP_FRAMECHANGED = 0x20, SWP_SHOWWINDOW = 0x40;
        static readonly IntPtr HWND_TOPMOST = new IntPtr(-1), HWND_NOTOPMOST = new IntPtr(-2);

        IntPtr hwnd;
        Color baseBg; CameraClearFlags baseFlags;

        void Start()
        {
            if (targetCamera == null) targetCamera = Camera.main;
            if (targetCamera != null) { baseBg = targetCamera.backgroundColor; baseFlags = targetCamera.clearFlags; }
            hwnd = GetActiveWindow();
            Apply();
        }

        void Apply()
        {
            if (hwnd == IntPtr.Zero) return;
            if (targetCamera != null)
            {
                if (transparent) { targetCamera.clearFlags = CameraClearFlags.SolidColor; targetCamera.backgroundColor = new Color(0f, 0f, 0f, 0f); }
                else { targetCamera.clearFlags = baseFlags; targetCamera.backgroundColor = baseBg; }
            }
            var m = new Margins { l = transparent ? -1 : 0, r = transparent ? -1 : 0, t = transparent ? -1 : 0, b = transparent ? -1 : 0 };
            DwmExtendFrameIntoClientArea(hwnd, ref m);
            int style = GetWindowLong(hwnd, GWL_STYLE);
            int bits = WS_BORDER | WS_CAPTION | WS_SYSMENU | WS_THICKFRAME;
            style = borderless ? (style & ~bits) : (style | bits);
            SetWindowLong(hwnd, GWL_STYLE, style);
            SetWindowPos(hwnd, alwaysOnTop ? HWND_TOPMOST : HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_FRAMECHANGED | SWP_SHOWWINDOW);
        }

        void Update()
        {
            if (Input.GetKeyDown(toggleKey)) { transparent = !transparent; Apply(); }
            if (dragWithRightMouse && Input.GetMouseButtonDown(1) && hwnd != IntPtr.Zero)
            {
                ReleaseCapture();
                SendMessage(hwnd, 0xA1, 2, 0);          // WM_NCLBUTTONDOWN, HTCAPTION: 窓を掴んで動かす
            }
        }
#else
        // エディタや Windows 以外では何もしない(見た目の確認はビルドで)
#endif
    }
}
