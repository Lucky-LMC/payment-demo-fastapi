from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
import qrcode
import base64
from io import BytesIO
import uuid
from datetime import datetime
from typing import Dict, List, Optional
import os
import hashlib
import requests

# ==================== 码支付配置 ====================
# 请在这里填写您的码支付配置信息
MAPAY_API_URL = "https://pay.yuvps.com/mapi.php"  # 码支付API地址（官方文档推荐使用mapi.php）
MAPAY_SUBMIT_URL = "https://pay.yuvps.com/submit.php"  # 码支付提交地址
MAPAY_PID = "你的对接pid"  # 商户ID
MAPAY_KEY = "你的对接key"  # 商户密钥
# ====================================================

app = FastAPI(title="文档付费阅读系统 - 码支付版本")

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件目录
if not os.path.exists("static"):
    os.makedirs("static")
app.mount("/static", StaticFiles(directory="static", html=True), name="static")

# 模拟文档数据库
DOCUMENTS = {
    1: {
        "id": 1,
        "title": "Python高级编程指南",
        "preview": "这是一本关于Python高级编程的指南...\n\n本书涵盖了装饰器、生成器、上下文管理器等高级特性。",
        "full_content": """Python高级编程指南

第一章：装饰器
装饰器是Python中非常强大的特性，它允许我们在不修改原函数的情况下增加额外的功能...

第二章：生成器
生成器是一种特殊的迭代器，使用yield关键字可以实现惰性求值...

第三章：上下文管理器
with语句配合上下文管理器可以优雅地处理资源的获取和释放...

第四章：元编程
Python的元类、描述符等特性让我们可以在运行时动态修改类的行为...

（完整内容...）""",
        "price": 0.01,
        "author": "张三"
    },
    2: {
        "id": 2,
        "title": "FastAPI实战教程",
        "preview": "FastAPI是一个现代、快速的Web框架...\n\n它基于标准Python类型提示。",
        "full_content": """FastAPI实战教程

第一章：快速入门
FastAPI是基于Starlette和Pydantic构建的高性能Web框架...

第二章：路由和请求处理
学习如何定义路由、处理各种HTTP方法...

第三章：数据验证
使用Pydantic模型进行自动数据验证...

第四章：数据库集成
集成SQLAlchemy进行数据库操作...

（完整内容...）""",
        "price": 0.01,
        "author": "李四"
    }
}

# 存储支付订单
ORDERS: Dict[str, dict] = {}


# ============== Pydantic Models ==============

class Document(BaseModel):
    id: int
    title: str
    preview: str
    price: float
    author: Optional[str] = None


class DocumentFull(BaseModel):
    id: int
    title: str
    full_content: str
    price: float
    author: Optional[str] = None


class PaymentRequest(BaseModel):
    document_id: int
    payment_type: str = "alipay"  # alipay, wxpay, qqpay


class PaymentResponse(BaseModel):
    order_id: str
    qr_code_url: str
    amount: float
    status: str
    message: str


class PaymentStatus(BaseModel):
    status: str
    order_id: str
    amount: float
    document_id: int
    paid_at: Optional[str] = None


# ============== 码支付Helper Functions ==============

def generate_mapay_sign(params: dict, key: str) -> str:
    """
    生成码支付签名
    签名算法（参考PHP SDK）：
    1. 过滤掉sign、sign_type和空值参数
    2. 按照key的字母顺序排序（ksort）
    3. 拼接成 key1=value1&key2=value2&...（注意最后没有&）
    4. 直接拼接商户密钥（不带&符号）
    5. MD5加密
    """
    # 过滤掉sign、sign_type和空值参数
    sign_params = {k: v for k, v in params.items() if k not in ['sign', 'sign_type'] and v != ''}
    
    # 按照key的字母顺序排序（模拟PHP的ksort）
    sorted_params = sorted(sign_params.items())
    
    # 构建签名字符串
    sign_str = '&'.join([f"{k}={v}" for k, v in sorted_params])
    # 注意：直接拼接key，不带&符号（这是关键！）
    sign_str += key
    
    # MD5加密
    sign = hashlib.md5(sign_str.encode('utf-8')).hexdigest()
    
    print("=" * 60)
    print("🔐 签名生成详情:")
    print(f"   原始参数: {params}")
    print(f"   过滤后参数: {sign_params}")
    print(f"   排序后参数: {sorted_params}")
    print(f"   签名字符串: {sign_str}")
    print(f"   MD5签名: {sign}")
    print("=" * 60)
    
    return sign


def verify_mapay_sign(params: dict, key: str, received_sign: str) -> bool:
    """
    验证码支付回调签名
    签名算法与生成签名一致
    """
    # 过滤掉sign、sign_type和空值参数
    sign_params = {k: v for k, v in params.items() if k not in ['sign', 'sign_type'] and v != ''}
    
    # 按照key的字母顺序排序
    sorted_params = sorted(sign_params.items())
    
    # 构建签名字符串
    sign_str = '&'.join([f"{k}={v}" for k, v in sorted_params])
    # 直接拼接key，不带&符号
    sign_str += key
    
    # MD5加密
    calculated_sign = hashlib.md5(sign_str.encode('utf-8')).hexdigest()
    
    print(f"🔐 验证签名参数: {sorted_params}")
    print(f"🔐 验证签名字符串: {sign_str}")
    print(f"🔐 计算签名: {calculated_sign}")
    print(f"🔐 接收签名: {received_sign}")
    
    return calculated_sign == received_sign


def create_mapay_payment(order_id: str, amount: float, subject: str, payment_type: str = "alipay") -> dict:
    """
    调用码支付API创建支付订单
    
    Args:
        order_id: 商户订单号
        amount: 订单金额
        subject: 商品名称
        payment_type: 支付方式 (alipay/wxpay/qqpay)
        
    Returns:
        包含支付信息的字典
    """
    try:
        # 异步通知地址（需http://格式的完整路径，不能加?id=123这类自定义参数）
        # 注意：根据官方文档，也可以使用 // 开头的协议相对URL
        notify_url = "https://issac-coagulable-plumply.ngrok-free.dev/api/mapay/notify"
        
        # 页面跳转同步通知页面路径（需http://格式的完整路径，不能加?id=123这类自定义参数）
        return_url = "https://issac-coagulable-plumply.ngrok-free.dev/api/mapay/return"
        
        # 构建请求参数
        params = {
            "pid": MAPAY_PID,
            "type": payment_type,
            "out_trade_no": order_id,
            "notify_url": notify_url,
            "return_url": return_url,
            "name": subject,
            "money": f"{amount:.2f}",
            "sitename": "文档付费阅读系统"
        }
        
        # 生成签名
        sign = generate_mapay_sign(params, MAPAY_KEY)
        params["sign"] = sign
        params["sign_type"] = "MD5"
        
        print(f"📝 创建码支付订单")
        print(f"   订单号: {order_id}")
        print(f"   金额: ¥{amount}")
        print(f"   商品: {subject}")
        print(f"   支付方式: {payment_type}")
        
        # 使用 submit.php 构建支付页面URL
        from urllib.parse import urlencode
        query_string = urlencode(params)
        payment_url = f"{MAPAY_SUBMIT_URL}?{query_string}"
        
        print(f"🚀 支付页面URL: {payment_url}")
        
        # 直接返回支付页面URL，让前端跳转
        return {
            'success': True,
            'payment_url': payment_url,
            'redirect': True,  # 跳转到码支付的支付页面
            'out_trade_no': order_id
        }
            
    except requests.exceptions.Timeout:
        print(f"❌ 码支付API请求超时")
        return {
            'success': False,
            'message': '码支付API请求超时'
        }
    except requests.exceptions.RequestException as e:
        print(f"❌ 码支付API请求异常: {str(e)}")
        return {
            'success': False,
            'message': f'码支付API请求异常: {str(e)}'
        }
    except Exception as e:
        print(f"❌ 创建码支付订单异常: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'message': f'创建码支付订单异常: {str(e)}'
        }


def generate_qr_code_base64(data: str) -> str:
    """生成二维码的Base64编码"""
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    img_base64 = base64.b64encode(buffer.getvalue()).decode()
    
    return f"data:image/png;base64,{img_base64}"


# ============== API Routes ==============

@app.get("/")
async def root():
    """根路径重定向到前端页面"""
    return RedirectResponse(url="/static/index.html")


@app.get("/api/documents", response_model=List[Document])
async def get_documents():
    """获取所有文档列表"""
    docs = []
    for doc in DOCUMENTS.values():
        docs.append(Document(
            id=doc["id"],
            title=doc["title"],
            preview=doc["preview"],
            price=doc["price"],
            author=doc.get("author")
        ))
    return docs


@app.get("/api/documents/{doc_id}", response_model=Document)
async def get_document(doc_id: int):
    """获取文档预览信息"""
    if doc_id not in DOCUMENTS:
        raise HTTPException(status_code=404, detail="文档不存在")
    
    doc = DOCUMENTS[doc_id]
    return Document(
        id=doc["id"],
        title=doc["title"],
        preview=doc["preview"],
        price=doc["price"],
        author=doc.get("author")
    )


@app.get("/api/documents/{doc_id}/full", response_model=DocumentFull)
async def get_document_full(doc_id: int):
    """获取完整文档（需要验证支付）"""
    if doc_id not in DOCUMENTS:
        raise HTTPException(status_code=404, detail="文档不存在")
    
    doc = DOCUMENTS[doc_id]
    
    # 检查是否有支付记录
    paid = False
    for order in ORDERS.values():
        if order['document_id'] == doc_id and order['status'] == 'success':
            paid = True
            break
    
    if not paid:
        raise HTTPException(status_code=403, detail="需要先支付才能查看完整文档")
    
    return DocumentFull(
        id=doc["id"],
        title=doc["title"],
        full_content=doc["full_content"],
        price=doc["price"],
        author=doc.get("author")
    )


@app.post("/api/create-payment")
async def create_payment(payment: PaymentRequest):
    """创建码支付订单"""
    doc_id = payment.document_id
    
    if doc_id not in DOCUMENTS:
        raise HTTPException(status_code=404, detail="文档不存在")
    
    doc = DOCUMENTS[doc_id]
    
    # 生成订单号
    order_id = f"DOC{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:8]}"
    
    # 调用码支付API创建支付订单
    mapay_result = create_mapay_payment(
        order_id=order_id,
        amount=doc['price'],
        subject=f"购买文档: {doc['title']}",
        payment_type=payment.payment_type
    )
    
    # 保存订单信息
    ORDERS[order_id] = {
        "order_id": order_id,
        "document_id": doc_id,
        "amount": doc['price'],
        "status": "pending",
        "payment_type": payment.payment_type,
        "created_at": datetime.now().isoformat()
    }
    
    if mapay_result.get('success'):
        payment_url = mapay_result.get('payment_url')
        
        print(f"✅ 码支付订单创建成功")
        print(f"   订单号: {order_id}")
        print(f"   支付链接: {payment_url}")
        
        # 返回支付URL，让前端跳转到码支付的支付页面
        return {
            "order_id": order_id,
            "payment_url": payment_url,
            "redirect": True,  # 跳转到码支付页面
            "amount": doc['price'],
            "status": "pending",
            "message": "正在跳转到支付页面..."
        }
    else:
        # 删除失败的订单
        del ORDERS[order_id]
        raise HTTPException(
            status_code=500,
            detail=mapay_result.get('message', '创建支付订单失败')
        )


@app.get("/api/check-payment/{order_id}", response_model=PaymentStatus)
async def check_payment(order_id: str):
    """检查支付状态"""
    if order_id not in ORDERS:
        raise HTTPException(status_code=404, detail="订单不存在")
    
    order = ORDERS[order_id]
    
    return PaymentStatus(
        status=order['status'],
        order_id=order_id,
        amount=order['amount'],
        document_id=order['document_id'],
        paid_at=order.get('paid_at')
    )


@app.get("/api/mapay/notify")
async def mapay_notify(request: Request):
    """码支付异步通知（GET方式）"""
    params = dict(request.query_params)
    
    print("=" * 60)
    print("📬 收到码支付异步通知 (GET)")
    print(f"   时间: {datetime.now().isoformat()}")
    print(f"   来源IP: {request.client.host}")
    print(f"   User-Agent: {request.headers.get('user-agent', 'N/A')}")
    print(f"   参数: {params}")
    print("=" * 60)
    
    # 验证签名
    received_sign = params.get('sign', '')
    if not verify_mapay_sign(params, MAPAY_KEY, received_sign):
        print("❌ 签名验证失败")
        return "fail"
    
    # 获取订单信息
    out_trade_no = params.get('out_trade_no')
    trade_status = params.get('trade_status')
    trade_no = params.get('trade_no')
    
    if out_trade_no in ORDERS and trade_status == 'TRADE_SUCCESS':
        ORDERS[out_trade_no]['status'] = 'success'
        ORDERS[out_trade_no]['paid_at'] = datetime.now().isoformat()
        ORDERS[out_trade_no]['trade_no'] = trade_no
        
        print(f"✅ 订单 {out_trade_no} 支付成功")
        print(f"   支付平台订单号: {trade_no}")
        
        return "success"
    
    return "fail"


@app.post("/api/mapay/notify")
async def mapay_notify_post(request: Request):
    """码支付异步通知（POST方式）"""
    form_data = await request.form()
    params = dict(form_data)
    
    print("=" * 60)
    print("📬 收到码支付异步通知 (POST)")
    print(f"   参数: {params}")
    print("=" * 60)
    
    # 验证签名
    received_sign = params.get('sign', '')
    if not verify_mapay_sign(params, MAPAY_KEY, received_sign):
        print("❌ 签名验证失败")
        return "fail"
    
    # 获取订单信息
    out_trade_no = params.get('out_trade_no')
    trade_status = params.get('trade_status')
    trade_no = params.get('trade_no')
    
    if out_trade_no in ORDERS and trade_status == 'TRADE_SUCCESS':
        ORDERS[out_trade_no]['status'] = 'success'
        ORDERS[out_trade_no]['paid_at'] = datetime.now().isoformat()
        ORDERS[out_trade_no]['trade_no'] = trade_no
        
        print(f"✅ 订单 {out_trade_no} 支付成功")
        print(f"   支付平台订单号: {trade_no}")
        
        return "success"
    
    return "fail"


@app.get("/api/mapay/return")
async def mapay_return(request: Request):
    """码支付同步跳转"""
    params = dict(request.query_params)
    
    print("=" * 60)
    print("🔙 收到码支付同步跳转")
    print(f"   参数: {params}")
    print("=" * 60)
    
    out_trade_no = params.get('out_trade_no')
    
    if out_trade_no and out_trade_no in ORDERS:
        order = ORDERS[out_trade_no]
        
        # 验证签名（可选，增强安全性）
        received_sign = params.get('sign', '')
        if received_sign and not verify_mapay_sign(params, MAPAY_KEY, received_sign):
            print("⚠️ 同步跳转签名验证失败")
        
        # 更新订单状态为成功（如果还未更新）
        if order['status'] != 'success':
            trade_status = params.get('trade_status')
            if trade_status == 'TRADE_SUCCESS':
                order['status'] = 'success'
                order['paid_at'] = datetime.now().isoformat()
                order['trade_no'] = params.get('trade_no', '')
                print(f"✅ 订单 {out_trade_no} 状态更新为支付成功")
        
        # 跳转到支付成功页面，显示支付详情
        return RedirectResponse(url=f"/static/payment-success.html?order_id={out_trade_no}")
    
    return HTMLResponse(content="<h1>订单不存在</h1><a href='/'>返回首页</a>")


@app.get("/api/order/{order_id}")
async def get_order_info(order_id: str):
    """查询订单详细信息"""
    if order_id not in ORDERS:
        raise HTTPException(status_code=404, detail="订单不存在")
    
    order = ORDERS[order_id]
    doc = DOCUMENTS.get(order['document_id'], {})
    
    return {
        "order_id": order_id,
        "document_id": order['document_id'],
        "document_title": doc.get('title', '未知文档'),
        "amount": order['amount'],
        "status": order['status'],
        "status_text": "已支付" if order['status'] == 'success' else "待支付",
        "payment_type": order.get('payment_type', 'alipay'),
        "created_at": order['created_at'],
        "paid_at": order.get('paid_at'),
        "payment_mode": "码支付"
    }


@app.get("/api/orders")
async def get_all_orders():
    """查看所有订单（调试用）"""
    return {
        "total": len(ORDERS),
        "orders": ORDERS
    }


@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "payment_provider": "码支付",
        "documents_count": len(DOCUMENTS),
        "orders_count": len(ORDERS),
        "config": {
            "pid": MAPAY_PID,
            "api_url": MAPAY_API_URL
        }
    }


if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("文档付费阅读系统 - 码支付版本")
    print("=" * 60)
    print(f"💳 支付方式: 码支付 (https://pay.yuvps.com/)")
    print(f"🆔 商户ID: {MAPAY_PID}")
    print(f"🌐 API地址: {MAPAY_API_URL}")
    print("=" * 60)
    print("📚 API文档: http://localhost:8001/docs")
    print("🌐 前端页面: http://localhost:8001/static/index.html")
    print("🏥 健康检查: http://localhost:8001/api/health")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8001)
