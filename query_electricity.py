"""
厦门海洋电费查询脚本
通过模拟选择楼栋 → 楼层 → 房间的流程，获取任意房间的剩余电量

用法:
    python query_electricity.py
    python query_electricity.py --mode query --building building1---1 --floor floor6---1---1 --room room10595---6---1---1 --room-name 1610
    python query_electricity.py --mode export --building building1---1 --floor floor6---1---1 --output floor6_export.json
"""

import requests
import json
import argparse
import sys
import random
import time
from datetime import datetime

# ===================== 配置文件 =====================
TOKEN = "ACAiyTMU7BGAAAAWPwAVGQ"
SITE_ID = "204729358168902978"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 16; 24129PN74C Build/BP2A.250605.031.A3; wv) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/146.0.7680.153 "
                  "Mobile Safari/537.36 XWEB/1460043 MMWEBSDK/20260201 MMWEBID/7945 "
                  "MicroMessenger/8.0.69.3040(0x2800455D) WeChat/arm64 Weixin NetType/WIFI "
                  "Language/zh_CN ABI/arm64",
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": f"http://wx.weiweixiao.net/index.php/Wap/ModZhjf/index/id/{SITE_ID}/token/{TOKEN}.html",
}


# ===================== Cookie生成 =====================

def make_cookies(idx=0):
    """生成随机 Cookie"""
    return {
        "PHPSESSID": f"c{idx:05d}sess{random.randint(10000, 99999)}",
        "think_language": "zh-CN",
        "wesite_user_openid": f"o9q7svu{idx:05d}openidfake",
        "HMACCOUNT": "A5CDA04D140B0C69",
        "SERVERID": "0d98de200d59084b0ac10f23dd0a1803|1774690007|1774686966",
    }


# ===================== API函数 =====================

def bind_room(session, cookies, building_id, building_name, floor_id, floor_name, room_id, room_name):
    """绑定房间"""
    plugin_param = json.dumps({
        "areaId": [building_id, floor_id],
        "areaName": [building_name, floor_name],
        "roomId": room_id,
        "roomName": room_name,
        "input_array": [],
    }, ensure_ascii=False)

    resp = session.post(
        "http://wx.weiweixiao.net/index.php/Wap/ModZhjf/bind.html",
        data={"id": SITE_ID, "token": TOKEN, "plugin_param": plugin_param},
        headers={**HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
        cookies=cookies,
        timeout=15,
    )
    return resp.json()


def query_electricity(session, cookies, floor_id):
    """查询电量"""
    resp = session.get(
        "http://wx.weiweixiao.net/index.php/Wap/ModZhjf/queryItem.html",
        params={
            "id": SITE_ID,
            "token": TOKEN,
            "query_type": "3",
            "plugin_param": json.dumps({"areaId": floor_id}),
            "_": str(int(time.time() * 1000)),
        },
        headers=HEADERS,
        cookies=cookies,
        timeout=15,
    )
    return resp.json()


def api_get(session, cookies, query_type, area_id=None):
    """通用查询接口"""
    params = {
        "id": SITE_ID,
        "token": TOKEN,
        "query_type": str(query_type),
        "_": str(int(time.time() * 1000)),
    }
    if area_id:
        params["plugin_param"] = json.dumps({"areaId": area_id})

    resp = session.get(
        "http://wx.weiweixiao.net/index.php/Wap/ModZhjf/queryItem.html",
        params=params,
        headers=HEADERS,
        cookies=cookies,
        timeout=15,
    )
    return resp.json()


def parse_area_name(name: str) -> str:
    """解析 areaId，提取可读名称"""
    if name.startswith("building"):
        return name.split("---")[0].replace("building", "楼栋")
    elif name.startswith("floor"):
        parts = name.split("---")
        return f"{parts[0].replace('floor', '')}层"
    elif name.startswith("room"):
        parts = name.split("---")
        return f"{parts[1]}楼"
    return name


# ===================== 交互式查询 =====================

def interactive_query():
    """交互式查询：引导用户选择楼栋 → 楼层 → 房间"""
    print("\n===== 厦门海洋电费查询 =====\n")

    session = requests.Session()
    cookies = make_cookies(0)

    # Step 1: 获取所有楼栋
    print("[1/3] 获取楼栋列表...")
    result = api_get(session, cookies, 1)
    if result.get("ret_code") != 0:
        print(f"获取楼栋失败: {result}")
        return

    buildings = result.get("ret_content", [])
    if not buildings:
        print("  楼栋列表为空，尝试逐一枚举...")
        buildings = []
        for i in range(1, 70):
            b_id = f"building{i}---1"
            r = api_get(session, cookies, 1, b_id)
            if r.get("ret_code") == 0 and r.get("ret_content"):
                buildings.append({"id": b_id, "name": parse_area_name(b_id)})
                print(f"  找到: {b_id} - {len(r.get('ret_content', []))} 层")

    print(f"\n  找到 {len(buildings)} 个楼栋:")
    for i, b in enumerate(buildings):
        print(f"  [{i+1}] {b['name']} (ID: {b['id']})")

    b_idx = input("\n请选择楼栋编号: ").strip()
    try:
        b_idx = int(b_idx) - 1
        building = buildings[b_idx]
    except:
        print("输入无效，退出。")
        return

    building_id = building["id"]
    building_name = building["name"]
    print(f"  已选择: {building_name} ({building_id})")

    # Step 2: 获取该楼栋的楼层
    print(f"\n[2/3] 获取楼层列表 (楼栋: {building_id})...")
    result = api_get(session, cookies, 1, building_id)
    if result.get("ret_code") != 0:
        print(f"获取楼层失败: {result}")
        return

    floors = result.get("ret_content", [])
    print(f"\n  找到 {len(floors)} 个楼层:")
    for i, f in enumerate(floors):
        print(f"  [{i+1}] {f['name']} (ID: {f['id']})")

    f_idx = input("\n请选择楼层编号: ").strip()
    try:
        f_idx = int(f_idx) - 1
        floor = floors[f_idx]
    except:
        print("输入无效，退出。")
        return

    floor_id = floor["id"]
    floor_name = floor["name"]
    print(f"  已选择: {floor_name} ({floor_id})")

    # Step 3: 获取该楼层的房间
    print(f"\n[3/3] 获取房间列表 (楼层: {floor_id})...")
    result = api_get(session, cookies, 2, floor_id)
    if result.get("ret_code") != 0:
        print(f"获取房间失败: {result}")
        return

    rooms = result.get("ret_content", [])
    print(f"\n  找到 {len(rooms)} 个房间:")
    for i, r in enumerate(rooms):
        print(f"  [{i+1}] {r['name']} (ID: {r['id']})")

    r_idx = input("\n请选择房间编号: ").strip()
    try:
        r_idx = int(r_idx) - 1
        room = rooms[r_idx]
    except:
        print("输入无效，退出。")
        return

    room_id = room["id"]
    room_name = room["name"]
    print(f"  已选择: {room_name} (ID: {room_id})")

    # Step 4: 绑定并查询
    print(f"\n[4/4] 绑定并查询电量...")
    bind_room(
        session, cookies,
        building_id, building_name,
        floor_id, floor_name,
        room_id, room_name
    )
    print(f"  绑定完成，继续查询...")

    query_result = query_electricity(session, cookies, floor_id)
    if query_result.get("ret_code") != 0:
        print(f"查询电量失败: {query_result}")
        return

    content = query_result.get("ret_content", {})
    meters = content.get("meterList", [])
    print("\n" + "=" * 40)
    print(f"  楼栋: {building_name}")
    print(f"  楼层: {floor_name}")
    print(f"  房间: {room_name}")
    print("=" * 40)
    for m in meters:
        print(f"  电表名称: {m['name']}")
        print(f"  类型: {m['type']}")
        print(f"  剩余电量: {m['surplus']} {m['unit']}")
        for info in m.get("info", []):
            print(f"  {info['key']}: {info['value']}")
    print("=" * 40)


# ===================== 直接查询指定房间 =====================

def query_room(building_id, floor_id, room_id, room_name="?"):
    """直接查询指定房间电量"""
    print(f"\n===== 直接查询房间 =====")
    print(f"  楼栋ID: {building_id}")
    print(f"  楼层ID: {floor_id}")
    print(f"  房间ID: {room_id}")

    session = requests.Session()
    cookies = make_cookies(0)

    print("\n[1] 绑定房间...")
    bind_result = bind_room(
        session, cookies,
        building_id, parse_area_name(building_id),
        floor_id, parse_area_name(floor_id),
        room_id, room_name
    )
    print(f"  绑定响应: {json.dumps(bind_result, ensure_ascii=False)[:200]}")

    print("\n[2] 查询电量...")
    result = query_electricity(session, cookies, floor_id)
    if result.get("ret_code") != 0:
        print(f"  [!] 查询失败: {result}")
        return result

    meters = result.get("ret_content", {}).get("meterList", [])
    print(f"\n{'─' * 40}")
    print(f"  房间: {room_name} ({room_id})")
    for m in meters:
        print(f"  剩余电量: {m['surplus']} {m['unit']}")
        print(f"  电表: {m['name']}")
        for info in m.get("info", []):
            print(f"  {info['key']}: {info['value']}")
    print(f"{'─' * 40}")
    return result


# ===================== 批量导出楼层全部房间 =====================

def export_floor(building_id, floor_id, floor_name="?"):
    """导出整层楼的全部房间电量数据"""
    print(f"\n===== 导出楼层全部房间 =====")
    print(f"  楼栋ID: {building_id}")
    print(f"  楼层ID: {floor_id}")

    session = requests.Session()
    cookies = make_cookies(0)

    # 获取房间列表
    result = api_get(session, cookies, 2, floor_id)
    if result.get("ret_code") != 0:
        print(f"获取房间列表失败: {result}")
        return None

    rooms = result.get("ret_content", [])
    print(f"  楼层共有 {len(rooms)} 个房间，开始逐个查询...")

    floor_data = {
        "building_id": building_id,
        "floor_id": floor_id,
        "floor_name": floor_name,
        "query_time": datetime.now().isoformat(),
        "rooms": [],
    }

    for i, room in enumerate(rooms):
        rid = room["id"]
        rname = room["name"]
        print(f"  [{i+1}/{len(rooms)}] 查询 {rname}...", end=" ")

        room_cookies = make_cookies(i)

        bind_room(
            session, room_cookies,
            building_id, parse_area_name(building_id),
            floor_id, parse_area_name(floor_id),
            rid, rname
        )

        r = query_electricity(session, room_cookies, floor_id)
        if r.get("ret_code") == 0:
            meters = r.get("ret_content", {}).get("meterList", [])
            if meters:
                m = meters[0]
                surplus = m.get("surplus", "?")
                unit = m.get("unit", "?")
                print(f"剩余 {surplus}{unit}")
                floor_data["rooms"].append({
                    "room_id": rid,
                    "room_name": rname,
                    "surplus": surplus,
                    "unit": unit,
                    "meter_name": m.get("name", ""),
                    "meter_type": m.get("type", ""),
                })
            else:
                print("无电表数据")
                floor_data["rooms"].append({"room_id": rid, "room_name": rname, "surplus": "?", "unit": ""})
        else:
            print(f"失败 ret_code={r.get('ret_code')}")
            floor_data["rooms"].append({"room_id": rid, "room_name": rname, "surplus": "?", "unit": ""})

    return floor_data


# ===================== 入口 =====================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="厦门海洋电费查询脚本")
    parser.add_argument("--mode", choices=["interactive", "query", "export"],
                        default="interactive", help="运行模式")
    parser.add_argument("--building", help="楼栋 ID，如 building1---1")
    parser.add_argument("--floor", help="楼层 ID，如 floor6---1---1")
    parser.add_argument("--room", help="房间 ID，如 room10595---6---1---1")
    parser.add_argument("--room-name", help="房间名称，如 1610")
    parser.add_argument("--output", help="导出 JSON 文件路径（export 模式）")

    args = parser.parse_args()

    if args.mode == "interactive":
        interactive_query()

    elif args.mode == "query":
        if not (args.building and args.floor and args.room):
            print("query 模式需要指定 --building --floor --room 参数")
            print("示例: python query_electricity.py --mode query --building building1---1 --floor floor6---1---1 --room room10595---6---1---1 --room-name 1610")
            sys.exit(1)
        query_room(args.building, args.floor, args.room, args.room_name or "?")

    elif args.mode == "export":
        if not (args.building and args.floor):
            print("export 模式需要指定 --building --floor 参数")
            print("示例: python query_electricity.py --mode export --building building1---1 --floor floor6---1---1")
            sys.exit(1)
        data = export_floor(args.building, args.floor)
        if data and args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"\n数据已保存到: {args.output}")
