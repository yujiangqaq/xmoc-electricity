# 厦门海洋电费系统 API 文档

> 从脚本调试中总结的经验与正确的请求构造方式。

---

## 一、请求构造要点

### 1.1 必须使用 `requests.Session`

所有请求必须通过 `Session` 对象发起，不要用裸的 `requests.get()` 或 `requests.post()`。

```python
session = requests.Session()

# GET 请求
resp = session.get(url, params=params, headers=HEADERS, cookies=cookies, timeout=15)

# POST 请求
resp = session.post(url, data=data, headers=headers, cookies=cookies, timeout=15)
```

**原因**：`Session` 会保持 TCP 连接，并在请求间自动管理状态，服务器能正确关联同一会话中的多次请求。裸请求每次都是新建连接，服务器可能拒绝关联。

### 1.2 `_` 参数必须是动态时间戳

每次请求的 `_` 参数必须使用当前时间的毫秒级时间戳，不能写死。

```python
"_": str(int(time.time() * 1000)),
```

**原因**：服务器会校验此参数，过旧或固定的时间戳会被拒绝。

### 1.3 Cookie 可以自动生成

Cookie 不需要手动抓包，使用随机生成即可：

```python
def make_cookies(idx=0):
    return {
        "PHPSESSID": f"c{idx:05d}sess{random.randint(10000, 99999)}",
        "think_language": "zh-CN",
        "wesite_user_openid": f"o9q7svu{idx:05d}openidfake",
        "HMACCOUNT": "A5CDA04D140B0C69",
        "SERVERID": "0d98de200d59084b0ac10f23dd0a1803|1774690007|1774686966",
    }
```

> 注意：`idx` 用于区分不同请求，并行查询时建议每个房间用不同的 idx。

---

## 二、核心接口

### 2.1 查询接口

```
GET http://wx.weiweixiao.net/index.php/Wap/ModZhjf/queryItem.html
```

**请求参数**

| 参数 | 说明 | 示例 |
|---|---|---|
| `id` | 场所 ID | `204729358168902978` |
| `token` | 授权 Token | `ACAiyTMU7BGAAAAWPwAVGQ` |
| `query_type` | 查询类型（见下表） | `1` / `2` / `3` |
| `plugin_param` | JSON 格式的区域 ID（大多数查询需要） | `{"areaId": "building1---1"}` |
| `_` | 当前时间戳（毫秒） | `1743200000000` |

**query_type 取值**

| 值 | 含义 | plugin_param |
|---|---|---|
| `1` | 不带 areaId → 获取楼栋列表<br>带楼栋 areaId → 获取该楼栋的楼层列表 | 省略 / `{"areaId":"building1---1"}` |
| `2` | 获取指定楼层的房间列表 | `{"areaId":"floor6---1---1"}` |
| `3` | 查询已绑定房间的电表数据 | `{"areaId":"floor6---1---1"}` |

**areaId 格式**

```
楼栋级：building<编号>---1
楼层级：floor<楼层号>---1---1
房间级：room<编号>---<楼层号>---1---1
```

**ret_code 响应码**

| 值 | 说明 |
|---|---|
| `0` | 成功 |
| `4` | session 无效，可忽略继续查询 |
| `11` | 需要绑定账号 |

---

### 2.2 绑定接口

```
POST http://wx.weiweixiao.net/index.php/Wap/ModZhjf/bind.html
Content-Type: application/x-www-form-urlencoded
```

**请求参数（Form Data）**

| 参数 | 说明 |
|---|---|
| `id` | 场所 ID |
| `token` | 授权 Token |
| `plugin_param` | JSON 字符串 |

**plugin_param 结构**

```json
{
  "areaId": ["building1---1", "floor6---1---1"],
  "areaName": ["楼栋名称", "楼层名称"],
  "roomId": "room10595---6---1---1",
  "roomName": "1610",
  "input_array": []
}
```

---

## 三、查询完整流程

```
步骤 1                    步骤 2                    步骤 3
query_type=1           query_type=2            POST bind.html
(获取楼栋/楼层)         (获取房间列表)          (绑定楼栋+楼层+房间)
areaId=building1---1 → areaId=floor6---1---1 →

步骤 4
query_type=3
(查询绑定房间电表数据)
areaId=floor6---1---1 ← 绑定后即可查到电量
```

注意：**步骤 3 和步骤 4 必须使用同一个 `Session` 和同一个 `Cookie`**，且绑定后无需检查返回值，直接继续查询。

---

## 四、Python 调用模板

```python
import requests
import json
import random
import time

TOKEN = "ACAiyTMU7BGAAAAWPwAVGQ"
SITE_ID = "204729358168902978"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 16; ...) ...",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": f"http://wx.weiweixiao.net/index.php/Wap/ModZhjf/index/id/{SITE_ID}/token/{TOKEN}.html",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

def make_cookies(idx=0):
    return {
        "PHPSESSID": f"c{idx:05d}sess{random.randint(10000, 99999)}",
        "think_language": "zh-CN",
        "wesite_user_openid": f"o9q7svu{idx:05d}openidfake",
        "HMACCOUNT": "A5CDA04D140B0C69",
        "SERVERID": "0d98de200d59084b0ac10f23dd0a1803|1774690007|1774686966",
    }

session = requests.Session()
cookies = make_cookies(0)

# 1. 绑定房间
session.post(
    "http://wx.weiweixiao.net/index.php/Wap/ModZhjf/bind.html",
    data={
        "id": SITE_ID,
        "token": TOKEN,
        "plugin_param": json.dumps({
            "areaId": ["building1---1", "floor6---1---1"],
            "areaName": ["楼栋名", "楼层名"],
            "roomId": "room10595---6---1---1",
            "roomName": "1610",
            "input_array": [],
        })
    },
    headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
    cookies=cookies,
    timeout=15,
)

# 2. 查询电量
resp = session.get(
    "http://wx.weiweixiao.net/index.php/Wap/ModZhjf/queryItem.html",
    params={
        "id": SITE_ID,
        "token": TOKEN,
        "query_type": "3",
        "plugin_param": json.dumps({"areaId": "floor6---1---1"}),
        "_": str(int(time.time() * 1000)),
    },
    headers=HEADERS,
    cookies=cookies,
    timeout=15,
)

meters = resp.json()["ret_content"]["meterList"]
print(meters[0]["surplus"], meters[0]["unit"])
```
