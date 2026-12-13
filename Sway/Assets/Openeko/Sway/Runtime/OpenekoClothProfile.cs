// 布の揺れの設定を、ファイル(プロフィール)として保存して使い回すための入れ物。
// 例: 左右のリボンに同じプロフィールを入れると、片方を変えれば両方そろって変わる。
//     霊夢・魔理沙など別のキャラでも、同じ「プリーツスカート」プロフィールを使い回せる。
// 作り方: Project ウィンドウで右クリック > Create > Openeko > 布の揺れプロフィール
//        または OpenekoCloth の Inspector の「今の設定をプロフィールに保存」ボタン。
// プロフィールはアセットなので、Play 中に変えた値も止めたあとそのまま残る。
// (Unity の決まりで、ファイル名とクラス名をそろえてある)
using UnityEngine;

namespace Openeko
{
    [CreateAssetMenu(menuName = "Openeko/布の揺れプロフィール", fileName = "ClothProfile")]
    public class OpenekoClothProfile : ScriptableObject
    {
        public OpenekoClothSettings settings = new OpenekoClothSettings();
        [TextArea(1, 3)] public string memo = "";
    }
}
