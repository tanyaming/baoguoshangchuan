#!/usr/bin/env python3
"""
测试货道号排序逻辑的脚本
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

def test_sorting():
    """测试排序逻辑"""
    
    # 测试数据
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
    ]
    
    print("排序前的数据:")
    for pkg in test_packages:
        sort_key = get_sort_key(pkg)
        print(f"  {pkg['packageId']}: {pkg['laneNumbers']} -> 排序键: {sort_key}")
    
    print("\n排序后的数据:")
    sorted_packages = sorted(test_packages, key=get_sort_key)
    for pkg in sorted_packages:
        sort_key = get_sort_key(pkg)
        print(f"  {pkg['packageId']}: {pkg['laneNumbers']} -> 排序键: {sort_key}")
    
    print("\n排序逻辑说明:")
    print("1. 优先级1: 单个货道号 (最高优先级)")
    print("2. 优先级2: 多个货道号 (中等优先级)")
    print("3. 优先级3: 无货道号 (最低优先级)")
    print("4. 在相同优先级内，按货道号格式排序:")
    print("   - 对于 'A~1~3' 格式: 先按字母A排序，再按数字1排序，最后按字母3排序")
    print("   - 对于简单格式: 按首字母排序")

if __name__ == "__main__":
    test_sorting()
