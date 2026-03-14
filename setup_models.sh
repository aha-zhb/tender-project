#!/bin/bash

# CodeBuddy自定义模型配置脚本
# 使用方法: ./setup_models.sh

echo "🚀 CodeBuddy自定义模型配置脚本"
echo "=================================="

# 检查是否在项目目录
if [ ! -f ".codebuddy/models.json" ]; then
    echo "❌ 错误：请在项目根目录运行此脚本"
    exit 1
fi

# 创建.env文件（如果不存在）
if [ ! -f ".env" ]; then
    echo "📝 创建.env文件..."
    cp .env.example .env
    echo "✅ .env文件已创建，请编辑该文件填入API密钥"
fi

# 显示当前配置
echo ""
echo "📋 当前配置状态:"
echo "----------------------------------"

# 检查环境变量
check_env_var() {
    local var_name=$1
    if [ -n "${!var_name}" ]; then
        echo "✅ $var_name: 已设置"
    else
        echo "❌ $var_name: 未设置"
    fi
}

echo "环境变量检查:"
check_env_var "MINIMAX_API_KEY"
check_env_var "SILICONFLOW_API_KEY"
check_env_var "DASHSCOPE_API_KEY"

# 检查模型配置文件
echo ""
echo "模型配置文件检查:"
if [ -f ".codebuddy/models.json" ]; then
    echo "✅ .codebuddy/models.json: 存在"
    
    # 检查是否有API密钥占位符
    if grep -q "YOUR_MINIMAX_API_KEY" ".codebuddy/models.json"; then
        echo "⚠️  检测到Minimax API密钥占位符"
    fi
    
    if grep -q "YOUR_SILICONFLOW_API_KEY" ".codebuddy/models.json"; then
        echo "⚠️  检测到SiliconFlow API密钥占位符"
    fi
    
    if grep -q "YOUR_DASHSCOPE_API_KEY" ".codebuddy/models.json"; then
        echo "⚠️  检测到DashScope API密钥占位符"
    fi
else
    echo "❌ .codebuddy/models.json: 不存在"
fi

# 设置环境变量的选项
echo ""
echo "🔧 配置选项:"
echo "1. 设置Minimax API密钥"
echo "2. 设置SiliconFlow API密钥"
echo "3. 设置DashScope API密钥"
echo "4. 测试所有模型连接"
echo "5. 生成示例coding plan"
echo "6. 退出"
echo ""

read -p "请选择操作 (1-6): " choice

case $choice in
    1)
        read -p "请输入Minimax API密钥: " minimax_key
        echo "export MINIMAX_API_KEY=\"$minimax_key\"" >> ~/.zshrc
        export MINIMAX_API_KEY="$minimax_key"
        echo "✅ Minimax API密钥已设置"
        ;;
    2)
        read -p "请输入SiliconFlow API密钥: " siliconflow_key
        echo "export SILICONFLOW_API_KEY=\"$siliconflow_key\"" >> ~/.zshrc
        export SILICONFLOW_API_KEY="$siliconflow_key"
        echo "✅ SiliconFlow API密钥已设置"
        ;;
    3)
        read -p "请输入DashScope API密钥: " dashscope_key
        echo "export DASHSCOPE_API_KEY=\"$dashscope_key\"" >> ~/.zshrc
        export DASHSCOPE_API_KEY="$dashscope_key"
        echo "✅ DashScope API密钥已设置"
        ;;
    4)
        echo "🔗 测试模型连接..."
        if command -v python3 &> /dev/null; then
            python3 test_model_connection.py
        else
            echo "❌ 需要Python3来运行测试脚本"
            echo "请安装Python3或手动测试"
        fi
        ;;
    5)
        echo "📝 生成示例coding plan..."
        if command -v python3 &> /dev/null; then
            python3 test_model_connection.py | grep -A 20 "生成的Coding Plan"
        else
            echo "❌ 需要Python3来运行测试脚本"
        fi
        ;;
    6)
        echo "👋 退出"
        exit 0
        ;;
    *)
        echo "❌ 无效选择"
        ;;
esac

echo ""
echo "💡 后续步骤:"
echo "1. 重启终端或运行 'source ~/.zshrc'"
echo "2. 启动CodeBuddy IDE"
echo "3. 在设置中选择配置的自定义模型"
echo "4. 开始使用自定义模型生成coding plan"

echo ""
echo "📚 更多信息请查看 README.md"