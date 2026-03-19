#!/usr/bin/env python3
"""将PDF文件转换为Markdown格式"""

import sys
import os

try:
    import pdfplumber
except ImportError:
    print("正在安装 pdfplumber...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pdfplumber"])
    import pdfplumber


def pdf_to_markdown(pdf_path: str, output_path: str = None) -> str:
    """将PDF转换为Markdown文本"""
    
    markdown_content = []
    
    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        print(f"PDF共 {total_pages} 页")
        
        for i, page in enumerate(pdf.pages, 1):
            print(f"正在处理第 {i}/{total_pages} 页...")
            
            # 提取文本
            text = page.extract_text()
            
            if text:
                # 添加页码标记
                markdown_content.append(f"\n## 第 {i} 页\n")
                markdown_content.append(text)
            
            # 尝试提取表格
            tables = page.extract_tables()
            if tables:
                for table in tables:
                    if table:
                        markdown_content.append("\n### 表格\n")
                        # 转换为 Markdown 表格格式
                        for row in table:
                            if row:
                                # 处理单元格
                                cells = [str(cell).replace('|', '\\|') if cell else '' for cell in row]
                                markdown_content.append("| " + " | ".join(cells) + " |")
                        # 添加分隔行（第二行）
                        if table[0]:
                            separator = "| " + " | ".join(["---"] * len(table[0])) + " |"
                            markdown_content.append(separator)
                        markdown_content.append("\n")
    
    # 合并为单个字符串
    result = "\n".join(markdown_content)
    
    # 如果指定了输出路径，保存文件
    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(result)
        print(f"已保存到: {output_path}")
    
    return result


if __name__ == "__main__":
    pdf_path = "/Users/zhanghongbin/CodeBuddy/招投标项目/skill.pdf"
    output_path = "/Users/zhanghongbin/CodeBuddy/招投标项目/skill.md"
    
    print(f"正在转换: {pdf_path}")
    markdown_text = pdf_to_markdown(pdf_path, output_path)
    print(f"\n转换完成！")
    print(f"内容长度: {len(markdown_text)} 字符")
