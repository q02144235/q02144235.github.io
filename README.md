# SileoRepoKit — q0124 源仓库配套文件

把本目录的**全部内容**上传到 `q02144235.github.io` 仓库**根目录**（覆盖同名文件）：

```
.github/workflows/build-repo.yml   ← 自动重建索引的工作流
make_repo.py                       ← 建源脚本（支持就地模式）
CydiaIcon.png                      ← 源图标
```

## 作用

此后**源仓库自己会维护索引**：

1. 插件构建完成后，把 deb 上传到源仓库的 **`debs/`** 文件夹
2. `build-repo.yml` 自动触发 → 重建 `Packages`/`Release`（deb 自动重命名为内容哈希名，防止缓存错位）→ 自动提交
3. GitHub Pages 自动部署，Sileo 刷新即可看到新插件

**多插件共存**：`debs/` 里放多少个 deb 都可以，索引会自动收录全部。

## 注意

- 首次使用时，把现有 `debs/` 里的 deb 保持原样即可（工作流会自动重命名并重建索引）
- 源 URL：`https://q02144235.github.io/`（源名 q0124）
- GitHub Pages 源配置保持：Branch `main`、目录 `/ (root)`
