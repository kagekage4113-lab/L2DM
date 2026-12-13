// 髪の揺れの設定を、ファイル(プロフィール)として保存して使い回すための入れ物。
// 例: ツインテールの左右に同じプロフィールを入れると、片方を変えれば両方そろって変わる。
// 作り方: Project ウィンドウで右クリック > Create > Openeko > 髪の揺れプロフィール
//        または OpenekoHair の Inspector の「今の設定をプロフィールに保存」ボタン。
// プロフィールはアセットなので、Play 中に変えた値も止めたあとそのまま残る。
// (Unity の決まりで、ファイル名とクラス名をそろえてある)
using UnityEngine;

namespace Openeko
{
    [CreateAssetMenu(menuName = "Openeko/髪の揺れプロフィール", fileName = "HairProfile")]
    public class OpenekoHairProfile : ScriptableObject
    {
        public OpenekoHairSettings settings = new OpenekoHairSettings();
        [TextArea(1, 3)] public string memo = "";
    }
}
