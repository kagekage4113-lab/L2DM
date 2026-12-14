using UnityEngine;
using UnityEngine.SceneManagement;

namespace OpenekoLD
{
    // Tキーの処理と口パクは従来のOpenekoLipSync。既存のLDシーンは保存し直さずに使える。
    public static class LDTestVoice
    {
        public static AudioClip Resolve(string scenePath, AudioClip current)
        {
            if (current && current.name != "Natural") return current;
            const string prefix = "Assets/LD/";
            if (string.IsNullOrEmpty(scenePath) || !scenePath.StartsWith(prefix, System.StringComparison.Ordinal)) return current;
            string folder = scenePath.Substring(prefix.Length).Split('/')[0];
            if (folder.Length == 0) return current;
            var clip = Resources.Load<AudioClip>("LDTestVoices/" + folder);
            if (!clip && (folder.EndsWith("_Nod") || folder.EndsWith("_30deg")))
                clip = Resources.Load<AudioClip>("LDTestVoices/" + folder.Substring(0,folder.LastIndexOf('_')));
            return clip ? clip : current;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Register()
        {
            SceneManager.sceneLoaded -= Assign;
            SceneManager.sceneLoaded += Assign;
        }

        static void Assign(Scene scene, LoadSceneMode mode)
        {
            if (!scene.path.StartsWith("Assets/LD/", System.StringComparison.Ordinal)) return;
            foreach (var root in scene.GetRootGameObjects())
            foreach (var lip in root.GetComponentsInChildren<Openeko.OpenekoLipSync>(true))
            {
                if (root.name != "Avatar_LD") continue;
                if (lip.testClip) lip.testClip = Resolve(scene.path, lip.testClip);
            }
        }
    }
}
