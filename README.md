文档付费阅读系统（码支付版）
=============================

本项目基于 FastAPI 构建了一个“文档付费阅读”示例应用，后端使用码支付（pay.yuvps.com）作为收款通道，前端使用 `static/` 目录下的静态页面进行交互。仓库默认包含一个示例数据集与完整的支付链路，便于快速体验与二次开发。

## 目录结构

- `main1.py`：FastAPI 服务入口，包含文档 API、订单逻辑、码支付签名与回调处理。
- `static/`：前端静态资源（首页、支付成功页、样式等），由 FastAPI 通过 `/static/*` 路径提供。
- `requirements.txt`：运行所需 Python 依赖列表。
- `venv/`：可选的本地虚拟环境（如不需要，可自行删除或忽略）。

## 环境要求

- Python 3.12（建议 3.10+）
- pip / uv工具链
- （可选）ngrok 或自建公网入口，用于接收码支付异步通知

## 快速开始

```bash
# 1. 创建并激活虚拟环境（可选）
python -m venv venv
.\venv\Scripts\activate           # Windows

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动服务
uvicorn main1:app --host 0.0.0.0 --port 8001
```

启动后可访问：

- Swagger 文档：`http://localhost:8001/docs`
- 静态页面：`http://localhost:8001/static/index.html`
- 健康检查：`http://localhost:8001/api/health`

## 码支付申请与配置

1. **注册与实名认证**
   - 打开 [https://pay.yuvps.com/](https://pay.yuvps.com/)。
   - 注册商户账号并完成实名认证（依据平台要求上传资料）。

2. **添加站点 / 应用**
   - 在商户后台创建一个新的应用或站点，填写业务说明、回调地址等。
   - 等待官方审核通过获取商户 ID（PID）和商户 KEY。

3. **配置回调地址**
   - 异步通知 `notify_url`：`https://你的域名/api/mapay/notify`
   - 同步跳转 `return_url`：`https://你的域名/api/mapay/return`
   - 本地开发可通过 ngrok 之类的内网穿透服务提供公网地址。

4. **填写项目配置**
   - 编辑 `main1.py` 顶部的 `MAPAY_PID`、`MAPAY_KEY`、`MAPAY_API_URL` 等常量。
   - 根据需要修改 `notify_url` 和 `return_url` 字段（位于 `create_mapay_payment()`）。
   - 重启服务生效。

5. **上线前检查**
   - 确认服务器能从公网访问，端口安全组放行。
   - 检查 FastAPI 服务日志，确认收到并正确处理 `mapay` 的 `notify` 和 `return` 请求。
   - 与码支付后台对账，确认金额、订单号一致。

## API 概览

- `GET /api/documents`：返回文档列表（预览 + 价格）。
- `GET /api/documents/{doc_id}`：单个文档预览。
- `GET /api/documents/{doc_id}/full`：完整文档（需支付成功的订单）。
- `POST /api/create-payment`：创建码支付订单并返回跳转链接。
- `GET /api/check-payment/{order_id}`：查询订单状态。
- `GET|POST /api/mapay/notify`：码支付异步通知（回调）。
- `GET /api/mapay/return`：码支付同步跳转。
- `GET /api/order/{order_id}`：订单详情。
- `GET /api/health`：服务健康信息。

详细请求/响应结构可通过 Swagger UI 查看。

## 常见问题

- **为什么创建订单后没有跳转？**  
  检查 `mapay_result` 是否为 `success`。失败时 API 会返回 500，并在服务器日志打印失败原因。

- **回调未生效怎么办？**  
  - 确保公网地址可访问且使用 HTTP/HTTPS 完整路径。
  - 查看服务器日志确认是否收到请求、签名是否验证成功。
  - 若本地开发，需借助 ngrok 等工具并保持隧道在线。

- **如何更换支付通道？**  
  当前版本只实现码支付。如需保留其他通道，可在新分支中集成，或参考历史目录中被删除的当面付实现。

## 进一步开发建议

- 将文档与订单持久化到数据库（如 PostgreSQL / SQLite）。
- 在 `ORDERS` 记录中增加更多字段（用户信息、过期时间等）。
- 增加后台管理界面（订单查询、退款等）。
- 引入配置文件 / 环境变量管理敏感信息，避免明文写入代码。

如需更多帮助，可在代码中搜索 `TODO` 或查看 `main1.py` 中的注释说明。祝开发顺利！