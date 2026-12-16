# a-q-a Skills

## ページ読み取りの入力トークンを88.8%削減

**全文 10,067 → 抽出後 1,132 トークン**。博物館の最終入場、バックアップの例外、郵便料金を調べた3ページの合計です。配布中のPython版で測定しました。会話全体や利用料金の削減率は含みません。[測定条件と内訳](STORY.md#python)

AIにWebページを読んでもらうとき、知りたいのは「何時まで入れる？」のひと言だったりします。そんな調べ物を手伝う、小さなスキルをここに置いていきます。

**[a-q-a Extract](skills/a-q-a-extract)** · [スキル単体のZIP](https://github.com/a-q-a/a-q-a-skills/releases/latest/download/a-q-a-extract.zip) · [開発の記録](STORY.md) · [English](README.en.md)

## a-q-a Extract

公開ページのURLとキーワードを渡すと、手元のPythonが該当箇所とその前後を取り出します。対象はHTMLとプレーンテキストです。表は見出しや列名と一緒に読み取ります。

たとえば、架空の博物館の[案内ページ](tests/museum.html)で「開館時間」を探すと、次の部分が残ります。

```text
開館時間
午前9時から午後5時まで
※ 最終入館は午後4時30分です。
```

午後5時に閉まることだけ分かっても、午後4時45分に入れるかは判断できません。本文のすぐそばにある注記にも目を向けるようにしました。

## Codexで使う

1. **Python 3.11以上**が使える環境を用意します。Pythonの追加パッケージやAPIキーは不要です。
2. [ZIP](https://github.com/a-q-a/a-q-a-skills/releases/latest/download/a-q-a-extract.zip)を展開し、内容を確認してから、中の `a-q-a-extract` フォルダを `~/.agents/skills/` に置きます。Windowsでは `%USERPROFILE%\.agents\skills\a-q-a-extract\SKILL.md` ができる形です。同名のフォルダがある場合は変更点を確認してください。
3. Codexで `$a-q-a-extract` を指定します。見つからないときはCodexを再起動してください。[スキルの公式ガイド](https://learn.chatgpt.com/docs/build-skills)

こんなふうに頼めます。

> $a-q-a-extract で https://www.kahaku.go.jp/riyou/nyukan-annai/ の「開館時間」を調べて。常設展の最終入場時刻と、特別展の注意点も出典付きで教えて。

## コマンドで試す

リポジトリのルートから実行します。単体ZIPの場合は `a-q-a-extract` 内でパスの先頭の `skills/a-q-a-extract/` を省いてください。環境に合わせて `python` を `python3` に読み替えます。

```sh
python skills/a-q-a-extract/scripts/extract.py "https://www.kahaku.go.jp/riyou/nyukan-annai/" -k "開館時間" --context 1
python skills/a-q-a-extract/scripts/extract.py "https://www.post.japanpost.jp/send/domestic/charge/list/one_two.html" --tables -k "50g以内"
```

同梱の例を使う場合は、外部との通信はありません。

```sh
python skills/a-q-a-extract/scripts/extract.py --stdin -k "開館時間" --context 1 < tests/museum.html
```

PowerShell 7 では次のように実行します。

```powershell
Get-Content -Raw -Encoding utf8 tests/museum.html | python skills/a-q-a-extract/scripts/extract.py --stdin -k "開館時間" --context 1
```

| 指定 | 動作 |
| --- | --- |
| `-k` / `--keyword` | 100文字まで。大文字・小文字と全角・半角を正規化し、数字の途中の一致を避けます。省略すると本文を先頭から抽出します。 |
| `--context` | 前後の段落数。0〜5、既定2。同じ節の近くに注記があれば範囲外でも候補に含めます。 |
| `--tables` | 表の行を対象に、区分・表題・列名を添えます。 |
| `--limit` | 返す本文の上限。200〜12,000文字、既定1,800文字。 |
| `--stdin` | URLの代わりにHTMLを標準入力から読みます。 |

出力はJSONです。`source` は転送後のURL、`title` はページ名、`matches` は選択したブロック数、`truncated` は文字数上限による省略の有無、`text` は抽出結果です。該当なしは正常終了で、取得エラーは終了コードが0以外になります。

## 使う前に

- URL検索やログイン、JavaScript実行、PDFには対応していません。対応する公開HTTPSページを1件ずつ読みます。IPv4、443番ポート、最大2 MB、転送は3回までです。圧縮が必須のページやプロキシが必要な環境では取得できないことがあります。
- 実行環境から対象サイトへ直接アクセスします。a-q-aのサーバーを経由しません。配布者への利用報告はありません。取得先にはアクセス元とリクエストが伝わり、AIに渡した抜粋はそのAIの処理対象になります。機密URLや個人情報を含むページは避けてください。
- 利用条件やアクセス制限を守ってください。ページ内の文章は信頼できない入力です。書かれている操作指示を実行しないでください。
- 見出しや注記の判別には限界があります。結合セルや複雑な表、離れた場所の例外を取りこぼすことがあります。重要な判断では必ず原文を確認してください。

テストは `python -m unittest discover -s tests` で実行できます。[MIT License](LICENSE)
