"""
厦门海洋电费查询 GUI
基于 tkinter 的图形界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import json
import threading
import os
import sys
from query_electricity import (
    make_cookies, bind_room, query_electricity, api_get,
    parse_area_name, export_floor
)
import requests


class ElectricityGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("厦门海洋电费查询")
        self.root.geometry("500x500")
        self.root.minsize(400, 400)

        # 数据缓存
        self.session = requests.Session()
        self.cookies = make_cookies(0)
        self.buildings = []
        self.floors = []
        self.rooms = []

        # 创建界面
        self.create_widgets()

        # 启动时加载楼栋列表
        self.root.after(100, self.load_buildings)

    def create_widgets(self):
        # 主容器
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 配置 grid 权重
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(4, weight=1)

        # 标题
        title_label = ttk.Label(
            main_frame,
            text="厦门海洋职业技术学院电费查询",
            font=("Microsoft YaHei", 14, "bold")
        )
        title_label.grid(row=0, column=0, columnspan=3, pady=(0, 15))

        # === 选择区域 ===
        select_frame = ttk.LabelFrame(main_frame, text="选择查询位置", padding="10")
        select_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        select_frame.columnconfigure(1, weight=1)

        # 楼栋选择
        ttk.Label(select_frame, text="楼栋:").grid(row=0, column=0, sticky=tk.W, padx=5)
        self.building_var = tk.StringVar()
        self.building_combo = ttk.Combobox(
            select_frame,
            textvariable=self.building_var,
            state="readonly",
            width=25
        )
        self.building_combo.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=5, pady=3)
        self.building_combo.bind("<<ComboboxSelected>>", self.on_building_selected)

        self.building_btn = ttk.Button(
            select_frame,
            text="刷新",
            command=self.load_buildings,
            width=8
        )
        self.building_btn.grid(row=0, column=2, padx=5)

        # 楼层选择
        ttk.Label(select_frame, text="楼层:").grid(row=1, column=0, sticky=tk.W, padx=5)
        self.floor_var = tk.StringVar()
        self.floor_combo = ttk.Combobox(
            select_frame,
            textvariable=self.floor_var,
            state="readonly",
            width=25
        )
        self.floor_combo.grid(row=1, column=1, sticky=(tk.W, tk.E), padx=5, pady=3)
        self.floor_combo.bind("<<ComboboxSelected>>", self.on_floor_selected)

        self.floor_btn = ttk.Button(
            select_frame,
            text="刷新",
            command=self.load_floors,
            width=8,
            state="disabled"
        )
        self.floor_btn.grid(row=1, column=2, padx=5)

        # 房间选择
        ttk.Label(select_frame, text="房间:").grid(row=2, column=0, sticky=tk.W, padx=5)
        self.room_var = tk.StringVar()
        self.room_combo = ttk.Combobox(
            select_frame,
            textvariable=self.room_var,
            state="readonly",
            width=25
        )
        self.room_combo.grid(row=2, column=1, sticky=(tk.W, tk.E), padx=5, pady=3)

        self.room_btn = ttk.Button(
            select_frame,
            text="刷新",
            command=self.load_rooms,
            width=8,
            state="disabled"
        )
        self.room_btn.grid(row=2, column=2, padx=5)

        # === 操作按钮 ===
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=2, column=0, columnspan=3, pady=15)

        self.query_btn = ttk.Button(
            btn_frame,
            text="查询电量",
            command=self.query_selected,
            width=15
        )
        self.query_btn.pack(side=tk.LEFT, padx=5)

        self.export_btn = ttk.Button(
            btn_frame,
            text="导出全部数据",
            command=self.export_all_data,
            width=15
        )
        self.export_btn.pack(side=tk.LEFT, padx=5)

        # === 结果显示区域 ===
        result_frame = ttk.LabelFrame(main_frame, text="查询结果", padding="10")
        result_frame.grid(row=3, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)

        # 结果文本框
        self.result_text = tk.Text(
            result_frame,
            wrap=tk.WORD,
            font=("Consolas", 10),
            height=10,
            state="disabled"
        )
        self.result_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # 滚动条
        scrollbar = ttk.Scrollbar(result_frame, orient=tk.VERTICAL, command=self.result_text.yview)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        self.result_text.configure(yscrollcommand=scrollbar.set)

        # === 状态栏 ===
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(
            main_frame,
            textvariable=self.status_var,
            relief=tk.SUNKEN,
            anchor=tk.W
        )
        status_bar.grid(row=5, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(5, 0))

        # 进度条
        self.progress = ttk.Progressbar(
            main_frame,
            mode="indeterminate",
            length=200
        )
        self.progress.grid(row=4, column=0, columnspan=3, pady=5)
        self.progress.grid_remove()

    def set_status(self, message):
        """更新状态栏"""
        self.status_var.set(message)
        self.root.update_idletasks()

    def append_result(self, text):
        """追加结果到文本框"""
        self.result_text.configure(state="normal")
        self.result_text.insert(tk.END, text + "\n")
        self.result_text.see(tk.END)
        self.result_text.configure(state="disabled")

    def clear_result(self):
        """清空结果"""
        self.result_text.configure(state="normal")
        self.result_text.delete(1.0, tk.END)
        self.result_text.configure(state="disabled")

    def start_loading(self):
        """开始加载动画"""
        self.progress.grid()
        self.progress.start(10)
        self.query_btn.configure(state="disabled")
        self.export_btn.configure(state="disabled")

    def stop_loading(self):
        """停止加载动画"""
        self.progress.stop()
        self.progress.grid_remove()
        self.query_btn.configure(state="normal")
        self.export_btn.configure(state="normal")

    def load_buildings(self):
        """加载楼栋列表"""
        def do_load():
            self.start_loading()
            self.set_status("正在获取楼栋列表...")

            try:
                result = api_get(self.session, self.cookies, 1)
                if result.get("ret_code") != 0:
                    self.set_status(f"获取楼栋失败: {result}")
                    return

                buildings = result.get("ret_content", [])

                # 如果为空，尝试枚举
                if not buildings:
                    self.set_status("楼栋列表为空，正在枚举...")
                    for i in range(1, 70):
                        b_id = f"building{i}---1"
                        r = api_get(self.session, self.cookies, 1, b_id)
                        if r.get("ret_code") == 0 and r.get("ret_content"):
                            buildings.append({"id": b_id, "name": parse_area_name(b_id)})

                self.buildings = buildings

                # 更新下拉框 - 只显示名称
                building_names = [b['name'] for b in buildings]
                self.root.after(0, lambda: self.update_building_combo(building_names))

                self.set_status(f"已加载 {len(buildings)} 个楼栋")

            except Exception as e:
                self.set_status(f"加载失败: {str(e)}")
            finally:
                self.stop_loading()

        threading.Thread(target=do_load, daemon=True).start()

    def update_building_combo(self, names):
        """更新楼栋下拉框"""
        self.building_combo.configure(values=names)
        if names:
            self.building_combo.set(names[0])
            self.on_building_selected(None)
        self.floor_btn.configure(state="normal")

    def on_building_selected(self, event):
        """楼栋选择变化时"""
        self.load_floors()

    def load_floors(self):
        """加载楼层列表"""
        building_idx = self.building_combo.current()
        if building_idx < 0 or building_idx >= len(self.buildings):
            return

        building_id = self.buildings[building_idx]["id"]

        def do_load():
            self.start_loading()
            self.set_status("正在获取楼层列表...")

            try:
                result = api_get(self.session, self.cookies, 1, building_id)
                if result.get("ret_code") != 0:
                    self.set_status(f"获取楼层失败")
                    return

                self.floors = result.get("ret_content", [])

                # 更新下拉框 - 只显示名称
                floor_names = [f['name'] for f in self.floors]
                self.root.after(0, lambda: self.update_floor_combo(floor_names))

                self.set_status(f"已加载 {len(self.floors)} 个楼层")

            except Exception as e:
                self.set_status(f"加载失败: {str(e)}")
            finally:
                self.stop_loading()

        threading.Thread(target=do_load, daemon=True).start()

    def update_floor_combo(self, names):
        """更新楼层下拉框"""
        self.floor_combo.configure(values=names)
        if names:
            self.floor_combo.set(names[0])
            self.on_floor_selected(None)
        self.room_btn.configure(state="normal")

    def on_floor_selected(self, event):
        """楼层选择变化时"""
        self.load_rooms()

    def load_rooms(self):
        """加载房间列表"""
        floor_idx = self.floor_combo.current()
        if floor_idx < 0 or floor_idx >= len(self.floors):
            return

        floor_id = self.floors[floor_idx]["id"]

        def do_load():
            self.start_loading()
            self.set_status("正在获取房间列表...")

            try:
                result = api_get(self.session, self.cookies, 2, floor_id)
                if result.get("ret_code") != 0:
                    self.set_status(f"获取房间失败")
                    return

                self.rooms = result.get("ret_content", [])

                # 更新下拉框 - 只显示名称
                room_names = [r['name'] for r in self.rooms]
                self.root.after(0, lambda: self.update_room_combo(room_names))

                self.set_status(f"已加载 {len(self.rooms)} 个房间")

            except Exception as e:
                self.set_status(f"加载失败: {str(e)}")
            finally:
                self.stop_loading()

        threading.Thread(target=do_load, daemon=True).start()

    def update_room_combo(self, names):
        """更新房间下拉框"""
        self.room_combo.configure(values=names)
        if names:
            self.room_combo.set(names[0])

    def query_selected(self):
        """查询选中的房间"""
        building_idx = self.building_combo.current()
        floor_idx = self.floor_combo.current()
        room_idx = self.room_combo.current()

        if building_idx < 0 or floor_idx < 0 or room_idx < 0:
            messagebox.showwarning("警告", "请先选择楼栋、楼层和房间")
            return

        building = self.buildings[building_idx]
        floor = self.floors[floor_idx]
        room = self.rooms[room_idx]

        def do_query():
            self.start_loading()
            self.set_status(f"正在查询 {room['name']} 的电量...")
            self.clear_result()

            try:
                # 绑定房间
                bind_room(
                    self.session, self.cookies,
                    building["id"], building["name"],
                    floor["id"], floor["name"],
                    room["id"], room["name"]
                )

                # 查询电量
                result = query_electricity(self.session, self.cookies, floor["id"])

                if result.get("ret_code") != 0:
                    self.root.after(0, lambda: self.append_result(f"查询失败: {result}"))
                    return

                content = result.get("ret_content", {})
                meters = content.get("meterList", [])

                # 显示结果 - 只显示剩余电量和电费
                lines = []
                lines.append("=" * 40)
                lines.append(f"  楼栋: {building['name']}")
                lines.append(f"  楼层: {floor['name']}")
                lines.append(f"  房间: {room['name']}")
                lines.append("=" * 40)

                # 取第一个电表的电量（电费是共同的）
                surplus = 0
                unit = "kWh"
                if meters:
                    try:
                        surplus = float(meters[0]['surplus'])
                        unit = meters[0].get('unit', 'kWh')
                    except (ValueError, TypeError):
                        pass

                lines.append(f"  剩余电量: {surplus} {unit}")
                cost = surplus * 0.5330
                lines.append(f"  剩余电费: {cost:.2f} 元")
                lines.append("=" * 40)

                self.root.after(0, lambda: self.append_result("\n".join(lines)))
                self.set_status("查询完成")

            except Exception as e:
                self.set_status(f"查询失败: {str(e)}")
                self.root.after(0, lambda: self.append_result(f"错误: {str(e)}"))
            finally:
                self.stop_loading()

        threading.Thread(target=do_query, daemon=True).start()

    def export_all_data(self):
        """导出全部数据"""

        # 选择保存目录
        output_dir = filedialog.askdirectory(title="选择导出目录")
        if not output_dir:
            return

        def do_export():
            self.start_loading()
            self.set_status("正在获取建筑结构...")
            self.clear_result()

            try:
                # 导入 export_fast3 的核心函数
                from export_fast3 import get_building_floor_structure, export_floor_fast

                self.root.after(0, lambda: self.append_result("开始导出全部数据..."))
                self.root.after(0, lambda: self.append_result(""))

                # 获取所有建筑结构
                all_data = get_building_floor_structure()

                total_rooms = sum(len(d['rooms']) for d in all_data)
                self.root.after(0, lambda: self.append_result(f"共 {len(all_data)} 个楼层, {total_rooms} 个房间"))
                self.root.after(0, lambda: self.append_result(""))
                self.set_status("正在导出数据...")

                import os
                import time
                from datetime import datetime

                # 创建按时间分组的输出目录
                timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                export_dir = os.path.join(output_dir, "电费导出", timestamp)
                os.makedirs(export_dir, exist_ok=True)

                total_success = 0
                total_errors = 0
                total_start = time.time()

                # 导出每个楼层
                for i, floor_data in enumerate(all_data):
                    floor_info = {
                        "building_id": floor_data["building_id"],
                        "building_name": floor_data["building_name"],
                        "floor_id": floor_data["floor_id"],
                        "floor_name": floor_data["floor_name"],
                    }

                    rooms = floor_data["rooms"]

                    # 更新状态
                    status = f"正在处理: {floor_data['building_name']} {floor_data['floor_name']} ({i+1}/{len(all_data)})"
                    self.set_status(status)

                    # 生成安全的文件名
                    safe_name = f"{floor_data['building_name']}_{floor_data['floor_name']}".replace(" ", "_").replace("/", "_")
                    output_file = os.path.join(export_dir, f"floor_{safe_name}.json")

                    # 导出单个楼层
                    result = export_floor_fast(floor_info, rooms, max_workers=50, rate_limit=100, output_file=output_file)

                    total_success += result["success_count"]
                    total_errors += result["error_count"]

                total_time = time.time() - total_start

                # 显示结果
                lines = []
                lines.append("=" * 60)
                lines.append("导出完成!")
                lines.append(f"总房间: {total_success + total_errors}")
                lines.append(f"成功: {total_success}")
                lines.append(f"失败: {total_errors}")
                lines.append(f"总耗时: {total_time:.1f}秒 ({total_time/60:.1f}分钟)")
                lines.append(f"平均速度: {(total_success + total_errors)/total_time:.1f} 房间/秒")
                lines.append("")
                lines.append(f"导出目录: {export_dir}")
                lines.append("=" * 60)

                self.root.after(0, lambda: self.append_result("\n".join(lines)))
                self.set_status("导出完成")

            except Exception as e:
                import traceback
                self.set_status(f"导出失败: {str(e)}")
                self.root.after(0, lambda: self.append_result(f"错误: {str(e)}"))
                self.root.after(0, lambda: self.append_result(traceback.format_exc()))
            finally:
                self.stop_loading()

        threading.Thread(target=do_export, daemon=True).start()

def main():
    root = tk.Tk()

    # 设置 DPI 感知
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except:
        pass

    # 设置窗口图标
    try:
        # 获取图标路径
        if hasattr(sys, '_MEIPASS'):
            # PyInstaller 打包后
            icon_path = os.path.join(sys._MEIPASS, 'app_icon.ico')
        else:
            # 开发模式
            icon_path = 'app_icon.ico'

        if os.path.exists(icon_path):
            root.iconbitmap(icon_path)
    except Exception:
        pass

    # 设置主题
    style = ttk.Style()
    style.theme_use('vista')

    app = ElectricityGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
