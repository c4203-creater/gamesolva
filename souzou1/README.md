# 創造実験 2026「解かれにくいゲームを設計する」

## 最初にやること（st端末で1回だけ）

uv（Python の実行に使う）と agy（AIのコーディングエージェント）を入れます。

```
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://antigravity.google/cli/install.sh | bash
source ~/.local/bin/env
uv --version
agy --version
```

最後の2行で版が表示されれば、入っています。続けて、このフォルダで `agy` を起動し、表示に従ってログインします。

```
cd souzou
agy
```

ここから先の分からないことは、agy に聞いてかまいません。

## ファイル

| ファイル | 中身 |
|---|---|
| `docs/課題説明.md` | 課題・日程・提出物・評価。最初に読む |
| `docs/ルーブリック.md` | 採点の基準 |
| `docs/企画シート.md` | 初回にチームで書き、12/3にMoodleに提出する企画シート |
| `kit/README.md` | キット（共通API・チェッカー・対戦スクリプト・見本のソルバー）の使い方。キットを使うかは自由 |

自分たちのゲームは `kit/games/` に、ソルバーは `kit/solvers/` に置きます。
