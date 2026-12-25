# 插件审核与使用风险 · Review and risk policy

## 安装前

第三方作者独立维护插件。请确认来源、版本、权限、网络目的地、数据处理方式及 AI Skill 内容。原生插件和后台服务能以当前用户权限执行代码。自动检查和人工审核都可能遗漏问题。只有在理解这些影响并信任发布者时才安装。自定义来源和本地文件不因播放器可以打开它们而获得市场背书。发现异常请停用插件，记录 ID、版本、平台与复现步骤，向维护者私下报告。请勿附带密钥、媒体内容或可识别个人的信息。

Third-party publishers maintain their own plugins. Check the publisher, version, permissions, network destinations, data handling and AI instructions before installation. Native code and services can act with your user privileges. Scanning and review can miss harmful behavior. Install only if you understand the impact and trust the publisher. Custom sources and local packages are outside market review. Disable suspect plugins and report the ID, version, platform and reproduction steps privately. Redact personal information, media and credentials.

## Maintainer checklist

1. Verify repository ownership, release tag and commit. Compare source changes from the last review. Verify authorship, license and permission to distribute code, assets, names and artwork. Reject misleading claims or copied branding.
2. Check the submission CI result, including asset digests, target platforms, preview limits and malware scan. Treat all files as untrusted. Never execute contributor code in a signing job. Rebuild and test in an isolated environment without real profiles or secrets.
3. Apply the highest review level warranted by actual behavior. Level 1 covers data-only themes and limited Wasm. Level 2 requires a maintainer to check every declared permission, data flow, AI tool, Skill and external destination. Level 3 covers native modules and services. Require two independent reviewers, an isolated reproducible build and per-target testing for this level. Record decisions on the PR. The automated level is advisory.
4. Review updates and added permissions again. Reject concealed downloads, unsolicited telemetry, credential collection, arbitrary instructions unrelated to declared tools, deceptive previews or attempts to evade review. Do not merge a community change that edits workflows, reserves an official ID, changes publisher or resets the first publication date.
5. Verify discovery, details, installation, removal and rollback in testing before approving the exact snapshot for stable. Keep signing keys separate. Protect the stable environment with required reviewers.

## Lifecycle

Use active for normal discovery, deprecated to lower priority, delisted to remove from discovery and revoked to block new installs and updates in a refreshed signed catalog. Preserve IDs. Do not silently delete installed files. For an urgent withdrawal, update the reviewed record, rebuild testing and promote immediately. Inform affected users of the versions, risks and recommended steps. Restore only after reviewing a corrected release.
