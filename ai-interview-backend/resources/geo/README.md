# 访问统计离线地区数据（可选）

API 从 `resources/geo/networks.csv` 读取有使用授权的 UTF-8 数据，表头为 `cidr,country,province`。例如（仅展示格式，文档保留地址不参与公网定位）：

```csv
cidr,country,province
192.0.2.0/24,示例国家,示例省份
2001:db8::/32,示例国家,
```

按最长前缀匹配 IPv4/IPv6；没有数据、文件无效、内网地址或没有命中时地区留空，不调用外部服务。首次使用后驻留进程内存，更新后重启 API。数据不随仓库分发，请确认来源、授权、内存占用及更新频率。

开发版 Compose 已只读挂载 resources。其他部署请将此目录只读挂载到 API 容器 `/app/resources/geo`，不要把库放进前端公开目录。更新前可先在测试环境验证匹配及资源消耗。
