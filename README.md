# OpenPlayer Market

A directory of reviewed releases. Authors keep the source, binaries, Skill and artwork in their own repository. This repository stores small JSON descriptors and tooling. Clients read signed Pages snapshots. No player events, user IDs or watch history are collected.

## 提交第三方插件

1. 在自己的公开仓库维护源码。用 OpenPlayer SDK 3 声明平台、权限和 AI 支持情况。AI 插件必须带可审核的 Skill。提供英文名称和用途，建议补充其他语言。主题仅包含数据，采用 complete、colors、icons 或 mixed 分类。
2. 用 openplayer-plugin doctor 检查环境，运行 test 和 package。用 verify 检查归档，再用 submit 生成 JSON。提交参数依次为本地包、许可证、完整 40 位提交号和首次正式发布的 UTC 日期。更新保留首次上架日期。服务型插件须补齐各目标平台的 serviceModules。
3. 在同一 GitHub Release 上传清单和清单对应的模块、Skill。标签为 v 加三段版本号。可额外上传最多六张静态 PNG 或 WebP，每张不超过 512 KiB 和 1920 × 1200，文件名使用内容的 SHA-256 小写十六进制，将文件名依次写入 previews。
4. 仅提交 entries/插件ID.json，填写 PR 模板。每次更新重新审查。不要在 PR 中放二进制包或密钥。遵循[审核与风险说明](POLICY.md)。

## Submit a plugin

Publish a stable GitHub release with a pinned source commit, SPDX license, matching manifest, runtime files and required AI guide. Run the CLI doctor, test, package, verify and submit commands. Add only entries/your.plugin.id.json to your PR. Use the first stable publication date in UTC and preserve it across updates. Upload up to six static PNG or WebP images, each at most 512 KiB and 1920 × 1200, named by lowercase SHA-256. Put those hashes in previews. See [review and risk policy](POLICY.md).

## Operate the catalog

- Use Python 3.11 or newer with cryptography and Pillow. Run `python -B -m unittest -v`. The large fixture builds 10,000 listings without network access.
- Import reviewed official plugin release metadata with `python import_official.py catalog-v5.json previews.json`. Use files from the same release. Only the protected maintainer path can import official updates. The community check rejects all changes to reserved identifiers. Verify the actual license for each entry. Do not commit staging fixtures. Publisher or withdrawal changes require a maintainer change.
- Protect main, require reviewer approval and require the submission check for community PRs. Keep workflow and policy changes separate. Enable Pages via GitHub Actions. Create protected testing and stable environments with independent Ed25519 SIGNING_SEED secrets (32-byte hex). Require approval for stable. Configure TESTING_PUBLIC and STABLE_PUBLIC as the respective public keys in hex. Pin both public keys at desktop build time with OPENPLAYER_MARKET_TESTING_KEYS and OPENPLAYER_MARKET_STABLE_KEYS. Comma-separated keys permit overlapping rotation. Never ship a private key.
- Bootstrap an empty state/public directory, archive the state folder as state.tar.gz and upload it once to a dedicated GitHub prerelease tagged market-state. Restrict changes to maintainers. The workflow replaces this asset, keeping all counters and immutable blobs outside the Git history. A missing state asset stops the job to avoid dropping an existing stable channel.
- On protected main the daily job samples public release counters and signs testing. Check the testing build, copy the SHA-256 of testing.json from the job, then dispatch with approved set to that hash. Promotion revalidates the snapshot and all assets before signing exactly its pages for stable. Root signatures expire after 14 days. A second daily job verifies the current stable signature, reorders only those approved rows using updated counters and renews the signature. New releases and withdrawals still require explicit promotion. If renewal is interrupted for 14 days, verify and promote a new testing snapshot. Keep backups of state for recovery. Clients reject lower or conflicting serials.
- The initial desktop endpoint is https://arechen.github.io/openplayer-market/. Test without publishing with `python market.py out --official catalog-v5.json --fixture`. It prints a disposable public key. Never use it for real publication.

## Discovery

The ranker groups by kind and log-normalizes 7-day growth (40%), 30-day growth (20%), acceleration over the last week (20%), cumulative observed downloads (10%) and a 14-day boost for new listings (10%). A daily tie-break rotates equally scored entries. First observations establish a baseline. Replacement asset IDs, repeated samples and negative changes cannot create extra growth. An outlying day has a bounded contribution. The first twelve results favor varied publishers and categories. Deprecated items appear last.

These signals estimate interest in distributed files. They cannot identify unique installs or distinguish upgrades and downloads outside OpenPlayer. No online model is needed.
