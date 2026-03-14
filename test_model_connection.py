#!/usr/bin/env python3
"""
测试自定义模型连接性的脚本
用于验证Minimax等模型的API连接是否正常
"""

import os
import json
import requests
from typing import Dict, Optional

def load_env_vars() -> Dict[str, str]:
    """加载环境变量"""
    env_vars = {}
    
    # 尝试从.env文件加载
    try:
        with open('.env', 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    if '=' in line:
                        key, value = line.split('=', 1)
                        env_vars[key.strip()] = value.strip().strip('"\'')
    except FileNotFoundError:
        print("⚠️  .env文件不存在，使用系统环境变量")
    
    # 从系统环境变量补充
    env_keys = ['MINIMAX_API_KEY', 'SILICONFLOW_API_KEY', 'DASHSCOPE_API_KEY', 'OPENAI_API_KEY']
    for key in env_keys:
        value = os.getenv(key)
        if value and key not in env_vars:
            env_vars[key] = value
    
    return env_vars

def test_minimax_connection(api_key: str) -> bool:
    """测试Minimax API连接"""
    if not api_key:
        print("❌ Minimax API密钥未设置")
        return False
    
    url = "https://api.minimax.chat/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    data = {
        "model": "abab5.5-chat",
        "messages": [
            {"role": "user", "content": "Hello, this is a test message."}
        ],
        "max_tokens": 10
    }
    
    try:
        response = requests.post(url, headers=headers, json=data, timeout=10)
        if response.status_code == 200:
            print("✅ Minimax API连接成功")
            return True
        else:
            print(f"❌ Minimax API连接失败: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        print(f"❌ Minimax API连接异常: {str(e)}")
        return False

def test_siliconflow_connection(api_key: str) -> bool:
    """测试硅基流动API连接"""
    if not api_key:
        print("❌ SiliconFlow API密钥未设置")
        return False
    
    url = "https://api.siliconflow.cn/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    data = {
        "model": "THUDM/glm-4-9b-chat",
        "messages": [
            {"role": "user", "content": "Hello, this is a test message."}
        ],
        "max_tokens": 10
    }
    
    try:
        response = requests.post(url, headers=headers, json=data, timeout=10)
        if response.status_code == 200:
            print("✅ SiliconFlow API连接成功")
            return True
        else:
            print(f"❌ SiliconFlow API连接失败: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        print(f"❌ SiliconFlow API连接异常: {str(e)}")
        return False

def generate_coding_plan(api_key: str, model_type: str = "minimax") -> Optional[str]:
    """使用模型生成简单的coding plan示例"""
    if not api_key:
        print("❌ API密钥未设置")
        return None
    
    if model_type == "minimax":
        url = "https://api.minimax.chat/v1/chat/completions"
        model = "abab5.5-chat"
    elif model_type == "siliconflow":
        url = "https://api.siliconflow.cn/v1/chat/completions"
        model = "THUDM/glm-4-9b-chat"
    else:
        print(f"❌ 不支持的模型类型: {model_type}")
        return None
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    prompt = """请为一个简单的招投标管理系统生成coding plan，包括：
1. 技术栈建议
2. 主要功能模块
3. 数据库表结构（3-5个核心表）
4. API设计要点
请用中文回答，简洁明了。"""
    
    data = {
        "model": model,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 500,
        "temperature": 0.7
    }
    
    try:
        print(f"🔄 正在使用{model_type}模型生成coding plan...")
        response = requests.post(url, headers=headers, json=data, timeout=30)
        
        if response.status_code == 200:
            result = response.json()
            content = result.get('choices', [{}])[0].get('message', {}).get('content', '')
            print(f"✅ {model_type}模型coding plan生成成功")
            return content
        else:
            print(f"❌ {model_type}模型请求失败: {response.status_code}")
            print(f"响应内容: {response.text}")
            return None
    except Exception as e:
        print(f"❌ {model_type}模型请求异常: {str(e)}")
        return None

def main():
    """主函数"""
    print("=" * 50)
    print("CodeBuddy 自定义模型连接测试工具")
    print("=" * 50)
    
    # 加载环境变量
    env_vars = load_env_vars()
    
    print("\n📋 环境变量检查:")
    for key, value in env_vars.items():
        masked_value = value[:4] + "*" * (len(value) - 8) + value[-4:] if len(value) > 8 else "***"
        print(f"  {key}: {masked_value if value else '未设置'}")
    
    print("\n🔗 API连接测试:")
    
    # 测试Minimax
    minimax_key = env_vars.get('MINIMAX_API_KEY')
    if minimax_key:
        test_minimax_connection(minimax_key)
    else:
        print("⏭️ 跳过Minimax测试（未设置API密钥）")
    
    # 测试SiliconFlow
    siliconflow_key = env_vars.get('SILICONFLOW_API_KEY')
    if siliconflow_key:
        test_siliconflow_connection(siliconflow_key)
    else:
        print("⏭️ 跳过SiliconFlow测试（未设置API密钥）")
    
    print("\n📝 生成Coding Plan示例:")
    
    # 使用可用的模型生成coding plan
    if minimax_key:
        plan = generate_coding_plan(minimax_key, "minimax")
        if plan:
            print("\n📋 Minimax生成的Coding Plan:")
            print("-" * 40)
            print(plan)
            print("-" * 40)
    
    elif siliconflow_key:
        plan = generate_coding_plan(siliconflow_key, "siliconflow")
        if plan:
            print("\n📋 SiliconFlow生成的Coding Plan:")
            print("-" * 40)
            print(plan)
            print("-" * 40)
    else:
        print("❌ 没有可用的API密钥进行coding plan生成测试")
    
    print("\n✅ 测试完成")
    print("\n💡 使用建议:")
    print("1. 确保API密钥正确设置")
    print("2. 检查网络连接")
    print("3. 确认API服务可用")
    print("4. 在CodeBuddy中配置模型后即可使用")

if __name__ == "__main__":
    main()