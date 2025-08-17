#!/usr/bin/env python3
"""
测试分页场景下货道号排序逻辑的脚本
"""

def get_sort_key(package):
    """
    获取包裹的排序键值
    排序优先级：单个货道号 > 多个货道号 > 未分配的
    对于货道号格式如 "A~1~3"，先按第一个英文字母排序，再按第二个数字排序，最后按第三个字母排序
    """
    lane_numbers = package.get('laneNumbers', [])
    
    # 如果没有货道号，返回最低优先级
    if not lane_numbers:
        return (3, 'ZZ', 999, 'ZZ')  # 优先级3，最大字母，最大数字，最大字母
    
    # 获取第一个货道号进行排序
    first_lane = lane_numbers[0] if lane_numbers else ''
    
    # 解析货道号格式，如 "A~1~3"
    if '~' in first_lane:
        parts = first_lane.split('~')
        if len(parts) >= 3:
            try:
                # 第一个部分：字母
                first_char = parts[0].upper() if parts[0] else 'Z'
                # 第二个部分：数字
                second_num = int(parts[1]) if parts[1].isdigit() else 999
                # 第三个部分：字母
                third_char = parts[2].upper() if parts[2] else 'Z'
                
                # 优先级：单个货道号 = 1，多个货道号 = 2
                priority = 1 if len(lane_numbers) == 1 else 2
                
                return (priority, first_char, second_num, third_char)
            except (ValueError, IndexError):
                pass
    
    # 简单格式或解析失败的情况
    first_char = first_lane[0].upper() if first_lane and first_lane[0].isalpha() else 'Z'
    priority = 1 if len(lane_numbers) == 1 else 2
    
    return (priority, first_char, 0, 'Z')

def simulate_pagination_with_sorting(all_packages, limit=5, offset=0):
    """
    模拟分页场景下的排序逻辑
    """
    print(f"\n=== 分页测试: limit={limit}, offset={offset} ===")
    
    # 第一步：对所有数据进行排序
    print("1. 对所有数据进行排序...")
    sorted_packages = sorted(all_packages, key=get_sort_key)
    
    print("排序后的完整数据:")
    for i, pkg in enumerate(sorted_packages):
        sort_key = get_sort_key(pkg)
        print(f"  [{i:2d}] {pkg['packageId']}: {pkg['laneNumbers']} -> 排序键: {sort_key}")
    
    # 第二步：基于排序后的数据进行分页
    print(f"\n2. 基于排序后的数据进行分页...")
    total_count = len(sorted_packages)
    start_idx = offset
    end_idx = offset + limit
    
    # 确保索引不越界
    if start_idx >= total_count:
        print(f"  offset {offset} 超出范围，返回空数据")
        return [], total_count
    
    end_idx = min(end_idx, total_count)
    
    # 返回分页后的数据
    paged_packages = sorted_packages[start_idx:end_idx]
    print(f"  分页结果: offset={offset}, limit={limit}, 返回条数={len(paged_packages)}")
    print(f"  分页范围: [{start_idx}:{end_idx}]")
    
    print("当前页数据:")
    for i, pkg in enumerate(paged_packages):
        actual_index = start_idx + i
        sort_key = get_sort_key(pkg)
        print(f"  [{actual_index:2d}] {pkg['packageId']}: {pkg['laneNumbers']} -> 排序键: {sort_key}")
    
    return paged_packages, total_count

def test_pagination_sorting():
    """测试分页场景下的排序逻辑"""
    
    # 测试数据 - 模拟真实的包裹数据
    test_packages = [
        {"packageId": "PKG1", "laneNumbers": ["A~1~3"]},           # 单个货道号，A开头
        {"packageId": "PKG2", "laneNumbers": ["B~2~1"]},           # 单个货道号，B开头
        {"packageId": "PKG3", "laneNumbers": ["A~1~1"]},           # 单个货道号，A开头，数字1
        {"packageId": "PKG4", "laneNumbers": ["A~2~1"]},           # 单个货道号，A开头，数字2
        {"packageId": "PKG5", "laneNumbers": ["A", "B"]},          # 多个货道号，A开头
        {"packageId": "PKG6", "laneNumbers": ["B", "C"]},          # 多个货道号，B开头
        {"packageId": "PKG7", "laneNumbers": ["C~1~2"]},           # 单个货道号，C开头
        {"packageId": "PKG8", "laneNumbers": []},                  # 无货道号
        {"packageId": "PKG9", "laneNumbers": ["A~1~2"]},           # 单个货道号，A开头，数字1，字母2
        {"packageId": "PKG10", "laneNumbers": ["D~1~1"]},          # 单个货道号，D开头
        {"packageId": "PKG11", "laneNumbers": ["E~1~1"]},          # 单个货道号，E开头
        {"packageId": "PKG12", "laneNumbers": ["F~1~1"]},          # 单个货道号，F开头
        {"packageId": "PKG13", "laneNumbers": ["G~1~1"]},          # 单个货道号，G开头
        {"packageId": "PKG14", "laneNumbers": ["H~1~1"]},          # 单个货道号，H开头
        {"packageId": "PKG15", "laneNumbers": ["I~1~1"]},          # 单个货道号，I开头
    ]
    
    print("=== 分页场景下货道号排序测试 ===")
    print(f"总数据量: {len(test_packages)} 条")
    
    # 测试不同的分页场景
    test_cases = [
        (5, 0),   # 第1页，每页5条
        (5, 5),   # 第2页，每页5条
        (5, 10),  # 第3页，每页5条
        (3, 0),   # 第1页，每页3条
        (3, 3),   # 第2页，每页3条
        (3, 6),   # 第3页，每页3条
        (10, 0),  # 第1页，每页10条
        (10, 10), # 第2页，每页10条
    ]
    
    for limit, offset in test_cases:
        simulate_pagination_with_sorting(test_packages, limit, offset)
    
    print("\n=== 排序逻辑说明 ===")
    print("1. 优先级1: 单个货道号 (最高优先级)")
    print("2. 优先级2: 多个货道号 (中等优先级)")
    print("3. 优先级3: 无货道号 (最低优先级)")
    print("4. 在相同优先级内，按货道号格式排序:")
    print("   - 对于 'A~1~3' 格式: 先按字母A排序，再按数字1排序，最后按字母3排序")
    print("   - 对于简单格式: 按首字母排序")
    print("\n5. 分页策略:")
    print("   - 先对所有数据进行排序")
    print("   - 再基于排序后的数据进行分页")
    print("   - 确保分页后的数据保持正确的排序顺序")

if __name__ == "__main__":
    test_pagination_sorting()
