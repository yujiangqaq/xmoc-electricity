"""
多Cookie并行电费查询系统 v2
- 并行多cookie绕过单cookie绑定限制
- 速率限制保护服务器
- 错误重试机制
"""

import requests
import json
import time
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Semaphore
from datetime import datetime
import argparse
import os

# ===================== 配置 =====================
TOKEN = "ACAiyTMU7BGAAAAWPwAVGQ"
SITE_ID = "204729358168902978"

UA = "Mozilla/5.0 (Linux; Android 16; 24129PN74C Build/BP2A.250605.031.A3; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/146.0.7680.153 Mobile Safari/537.36 XWEB/1460043 MMWEBSDK/20260201 MMWEBID/7945 MicroMessenger/8.0.69.3040(0x2800455D) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64"

BASE_HEADERS = {
    "User-Agent": UA,
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": f"http://wx.weiweixiao.net/index.php/Wap/ModZhjf/index/id/{SITE_ID}/token/{TOKEN}.html",
}

# ===================== Cookie生成 =====================

def make_cookies(idx):
    """生成fake cookie用于并行查询"""
    return {
        "PHPSESSID": f"c{idx:05d}sess{random.randint(10000,99999)}",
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
        f"http://wx.weiweixiao.net/index.php/Wap/ModZhjf/bind.html",
        data={"id": SITE_ID, "token": TOKEN, "plugin_param": plugin_param},
        headers={**BASE_HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
        cookies=cookies,
        timeout=15,
    )
    return resp.json()


def query_electricity(session, cookies, floor_id):
    """查询电量"""
    resp = session.get(
        f"http://wx.weiweixiao.net/index.php/Wap/ModZhjf/queryItem.html",
        params={
            "id": SITE_ID,
            "token": TOKEN,
            "query_type": "3",
            "plugin_param": json.dumps({"areaId": floor_id}),
            "_": str(int(time.time() * 1000)),
        },
        headers=BASE_HEADERS,
        cookies=cookies,
        timeout=15,
    )
    return resp.json()


# ===================== 速率限制器 =====================

class RateLimiter:
    """简单的速率限制器"""
    def __init__(self, max_per_second):
        self.max_per_second = max_per_second
        self.interval = 1.0 / max_per_second if max_per_second > 0 else 0
        self.last_request = 0
        self.lock = __import__('threading').Lock()

    def wait(self):
        if self.interval > 0:
            with self.lock:
                now = time.time()
                elapsed = now - self.last_request
                if elapsed < self.interval:
                    time.sleep(self.interval - elapsed)
                self.last_request = time.time()


# ===================== 并行查询 =====================

def query_room_parallel(args):
    """并行查询单个房间"""
    rate_limiter, cookies, room_info, retries = args

    rate_limiter.wait()  # 速率限制

    session = requests.Session()
    building_id, building_name = room_info["building_id"], room_info["building_name"]
    floor_id, floor_name = room_info["floor_id"], room_info["floor_name"]
    room_id, room_name = room_info["room_id"], room_info["room_name"]

    for attempt in range(retries):
        try:
            # 绑定
            bind_result = bind_room(session, cookies, building_id, building_name,
                                   floor_id, floor_name, room_id, room_name)

            # 查询
            query_result = query_electricity(session, cookies, floor_id)

            if query_result.get("ret_code") == 0:
                meters = query_result.get("ret_content", {}).get("meterList", [])
                if meters:
                    meter = meters[0]
                    surplus_value = meter.get("surplus", "?")
                    # 尝试转换为数值类型
                    try:
                        surplus_value = float(surplus_value) if surplus_value != "?" else None
                    except (ValueError, TypeError):
                        surplus_value = None

                    return {
                        "room": room_name,
                        "surplus": surplus_value,
                    }

            # 如果绑定失败但查询成功（可能用之前的绑定）
            if query_result.get("ret_code") == 0:
                meters = query_result.get("ret_content", {}).get("meterList", [])
                if meters:
                    surplus_value = meters[0].get("surplus", "?")
                    try:
                        surplus_value = float(surplus_value) if surplus_value != "?" else None
                    except (ValueError, TypeError):
                        surplus_value = None

                    return {
                        "room": room_name,
                        "surplus": surplus_value,
                    }

        except Exception as e:
            if attempt == retries - 1:
                return {
                    "room": room_name,
                    "surplus": None,
                    "error": str(e)[:50],
                }
            time.sleep(0.5 * (attempt + 1))

    return {
        "room": room_name,
        "surplus": None,
        "error": "FAILED",
    }


def export_floor_fast(floor_info, rooms, max_workers, rate_limit, output_file):
    """
    快速导出整个楼层

    Args:
        floor_info: dict with building_id, building_name, floor_id, floor_name
        rooms: list of dicts with room_id, room_name
        max_workers: 最大并发数
        rate_limit: 每秒最大请求数 (0=无限制)
        output_file: 输出文件路径
    """
    rate_limiter = RateLimiter(rate_limit)

    # 准备任务
    tasks = [
        (rate_limiter, make_cookies(i), {**floor_info, **room}, 3)
        for i, room in enumerate(rooms)
    ]

    results = []
    total = len(tasks)
    success = 0
    errors = 0
    start_time = time.time()

    print(f"开始查询 {total} 个房间 (并发:{max_workers}, 速率:{rate_limit}/s)")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(query_room_parallel, task): task for task in tasks}

        for i, future in enumerate(as_completed(futures)):
            result = future.result()
            results.append(result)

            # 新格式：有error字段或surplus为None表示失败
            if "error" in result or result.get("surplus") is None:
                errors += 1
            else:
                success += 1

            # 每10个房间显示进度
            if (i + 1) % 10 == 0 or (i + 1) == total:
                elapsed = time.time() - start_time
                rate = (i + 1) / elapsed if elapsed > 0 else 0
                eta = (total - i - 1) / rate if rate > 0 else 0
                print(f"\r  进度: {i+1}/{total} ({success}成功, {errors}失败) {rate:.1f}房间/秒 ETA:{eta:.0f}s", end="", flush=True)

    print()  # 换行

    # 分离成功和失败的房间
    rooms = []
    errors_list = []

    for result in results:
        if "error" in result or result.get("surplus") is None:
            errors_list.append({
                "room": result["room"],
                "error": result.get("error", "未知错误")
            })
        else:
            rooms.append({
                "room": result["room"],
                "surplus": result["surplus"]
            })

    # 保存结果
    output_data = {
        "building": floor_info["building_name"],
        "floor": floor_info["floor_name"],
        "unit": "度",
        "query_time": datetime.now().isoformat(),
        "rooms": rooms,
        "errors": errors_list,
    }

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    return {
        "room_count": len(results),
        "success_count": len(rooms),
        "error_count": len(errors_list),
    }


def get_building_floor_structure():
    """获取所有楼栋和楼层结构（并行优化版本）"""
    print("获取建筑结构...")

    def api_get(query_type, area_id=None):
        params = {
            "id": SITE_ID,
            "token": TOKEN,
            "query_type": str(query_type),
            "_": str(int(time.time() * 1000)),
        }
        if area_id:
            params["plugin_param"] = json.dumps({"areaId": area_id})

        resp = requests.get(
            "http://wx.weiweixiao.net/index.php/Wap/ModZhjf/queryItem.html",
            params=params,
            headers=BASE_HEADERS,
            cookies=make_cookies(random.randint(0, 99999)),
            timeout=15,
        )
        return resp.json()

    # 获取楼栋列表
    result = api_get(1)
    buildings = result.get("ret_content", []) if result.get("ret_code") == 0 else []
    print(f"找到 {len(buildings)} 个楼栋")

    all_data = []

    # 并行查询每个楼栋的楼层和房间
    def process_building(building):
        b_id, b_name = building["id"], building["name"]

        # 获取楼层列表
        result = api_get(1, b_id)
        floors = result.get("ret_content", []) if result.get("ret_code") == 0 else []

        building_data = []
        for floor in floors:
            f_id, f_name = floor["id"], floor["name"]

            # 获取房间列表
            result = api_get(2, f_id)
            rooms = result.get("ret_content", []) if result.get("ret_code") == 0 else []

            building_data.append({
                "building_id": b_id,
                "building_name": b_name,
                "floor_id": f_id,
                "floor_name": f_name,
                "rooms": [{"room_id": r["id"], "room_name": r["name"]} for r in rooms],
            })

        return building_data

    # 使用线程池并行处理楼栋
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(process_building, b) for b in buildings]

        for i, future in enumerate(as_completed(futures)):
            try:
                building_data = future.result()
                all_data.extend(building_data)
                print(f"\r  进度: {i+1}/{len(buildings)} 个楼栋", end="", flush=True)
            except Exception as e:
                print(f"\n  [警告] 处理楼栋失败: {e}")

    print(f"\n共 {len(all_data)} 个楼层")

    return all_data


# ===================== 主程序 =====================

def main():
    parser = argparse.ArgumentParser(description="多Cookie并行电费查询")
    parser.add_argument("--workers", type=int, default=50, help="最大并发数 (默认:50)")
    parser.add_argument("--rate", type=int, default=100, help="每秒最大请求数 (默认:100, 0=无限制)")
    parser.add_argument("--floor", help="只导出指定楼层: buildingId-floorId (如: building1---1-floor6---1---1)")
    parser.add_argument("--building", help="只导出指定楼栋 (如: building1---1)")
    parser.add_argument("--output", default="./fast_export", help="输出目录")
    parser.add_argument("--test", type=int, default=0, help="测试模式: 只查N个房间")

    args = parser.parse_args()

    # 创建按时间分组的输出目录
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    output_dir = os.path.join(args.output, timestamp)
    os.makedirs(output_dir, exist_ok=True)

    print("=" * 60)
    print(f"多Cookie并行电费查询")
    print(f"并发数: {args.workers}, 速率限制: {args.rate}/s")
    print(f"输出目录: {output_dir}")
    print("=" * 60)

    # 获取结构
    all_data = get_building_floor_structure()

    if args.floor:
        # 只导出指定楼层: building1---1-floor6---1---1
        # 用 -floor6 分割，取第一部分作为 building_id，剩余部分加上 floor6
        parts = args.floor.split("-floor6")
        b_id = parts[0]
        f_id = "floor6" + parts[1] if len(parts) > 1 else args.floor
        all_data = [d for d in all_data if d["building_id"] == b_id and d["floor_id"] == f_id]
    elif args.building:
        all_data = [d for d in all_data if d["building_id"] == args.building]

    print(f"\n待处理: {len(all_data)} 个楼层, {sum(len(d['rooms']) for d in all_data)} 个房间")

    if args.test > 0:
        print(f"[测试模式] 只查询前 {args.test} 个房间")

    total_rooms = 0
    total_success = 0
    total_errors = 0
    total_start = time.time()

    for floor_data in all_data:
        floor_info = {
            "building_id": floor_data["building_id"],
            "building_name": floor_data["building_name"],
            "floor_id": floor_data["floor_id"],
            "floor_name": floor_data["floor_name"],
        }

        rooms = floor_data["rooms"]
        if args.test > 0 and total_rooms >= args.test:
            break

        if args.test > 0:
            remaining = args.test - total_rooms
            rooms = rooms[:remaining]

        print(f"\n[{floor_data['building_name']}] {floor_data['floor_name']} ({len(rooms)}房间)")

        safe_name = f"{floor_data['building_name']}_{floor_data['floor_name']}".replace(" ", "_").replace("/", "_")
        output_file = os.path.join(output_dir, f"floor_{safe_name}.json")

        result = export_floor_fast(floor_info, rooms, args.workers, args.rate, output_file)

        total_rooms += result["room_count"]
        total_success += result["success_count"]
        total_errors += result["error_count"]

        if args.test > 0 and total_rooms >= args.test:
            break

    total_time = time.time() - total_start

    # 生成索引文件
    try:
        print("\n生成索引文件...")
        index_file = os.path.join(output_dir, "index.json")

        # 统计校区信息
        campuses = {"思明": {"buildings": set(), "rooms": 0}, "翔安": {"buildings": set(), "rooms": 0}}
        files = []  # 文件列表

        # 重新读取所有导出的JSON文件来统计
        for filename in os.listdir(output_dir):
            if filename.startswith("floor_") and filename.endswith(".json"):
                files.append(filename)
                try:
                    with open(os.path.join(output_dir, filename), "r", encoding="utf-8") as f:
                        data = json.load(f)
                        building = data.get("building", "")
                        room_count = len(data.get("rooms", []))

                        # 判断校区
                        campus = "思明" if building.startswith("思明") else "翔安"
                        campuses[campus]["buildings"].add(building)
                        campuses[campus]["rooms"] += room_count
                except Exception as e:
                    print(f"  [警告] 读取文件 {filename} 失败: {e}")

        # 转换set为count
        for campus in campuses:
            campuses[campus]["buildings"] = len(campuses[campus]["buildings"])

        index_data = {
            "timestamp": timestamp,
            "path": timestamp,
            "total_rooms": total_success,
            "campuses": campuses,
            "files": files,
        }

        with open(index_file, "w", encoding="utf-8") as f:
            json.dump(index_data, f, ensure_ascii=False, indent=2)

        # 更新主索引文件
        main_index_file = os.path.join(args.output, "index.json")
        try:
            if os.path.exists(main_index_file):
                with open(main_index_file, "r", encoding="utf-8") as f:
                    main_index = json.load(f)
            else:
                main_index = {"exports": []}

            main_index["exports"].append(index_data)

            with open(main_index_file, "w", encoding="utf-8") as f:
                json.dump(main_index, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"  [警告] 更新主索引文件失败: {e}")

    except Exception as e:
        print(f"  [错误] 生成索引文件失败: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 60)
    print("导出完成!")
    print(f"总房间: {total_rooms}, 成功: {total_success}, 失败: {total_errors}")
    print(f"总耗时: {total_time:.1f}秒 ({total_time/60:.1f}分钟)")
    print(f"平均速度: {total_rooms/total_time:.1f} 房间/秒")
    print(f"索引文件: {main_index_file}")
    print("=" * 60)


if __name__ == "__main__":
    main()
