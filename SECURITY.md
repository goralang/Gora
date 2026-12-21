# 安全问题报告

若问题可能导致未授权访问、数据泄露或执行非预期代码，请勿在公开 Issue、PR、日志或讨论中附上复现细节。

## 私下报告

登录 GitHub，打开[私密漏洞报告表单](https://github.com/goralang/Gora/security/advisories/new)，也可在仓库 [Security](https://github.com/goralang/Gora/security) 页面选择 **Report a vulnerability**。后续沟通请留在该私密报告中。

请提供 `gorac version`、系统与架构、影响范围、触发条件、最小复现和已知缓解办法。请使用虚构数据，删除凭据、真实用户信息与内部地址。

## 版本与修复

请注明问题在[当前稳定版](https://github.com/goralang/Gora/releases/latest)是否仍存在。请附目标平台和 Clang 版本。若问题涉及编译器归档或引导材料，请附来源和 SHA-256。不要在公开报告中粘贴可能含敏感数据的 IR。

v2.0.0 正式发布后，早期版本全部停止维护，不提供旧版安全补丁或回移。若不确定问题是否影响仍受支持的版本，请继续私下报告。维护者将核查影响范围，在仍受支持的版本中处理。请与维护者协调披露时间。

普通编译错误、功能建议和安装问题见[获取帮助](SUPPORT.md)。
