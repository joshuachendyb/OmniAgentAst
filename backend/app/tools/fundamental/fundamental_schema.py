
# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-25 - 小欧 - description去冗余: 移除与类型声明重复的必填/可选/默认描述(5处)
# 2026-07-30 - 小沈 - ToolSearchInput: 新增类docstring(含分类列表示例), query description从"工具名称类型的关键词"改为"备用工具的关键词", 与注册端/prompt端语义对齐
# 2026-07-31 - 小欧 - ShellInput: 新增Windows命令弃用提醒(wmic/w32tm), command description补充弃用命令注意事项
# 2026-08-05 - 小欧 - ToolSearchInput: 说明多分类关键词一次搜索即注入多个分类整类工具; 补充"词不拆字"分词与无命中/纯符号返回未匹配提示
# 2026-10-14 - 小欧 - ToolSearchInput docstring: 旧关键词示例换成实测清单(可用词7类31个/禁用词31个/易错对照4条);
#   删死词"进程"(零命中且无对应工具)、"看图"(应"图片")。清单只存此处, 注册端与prompt端不重复
# 2026-11-13 商量 - 后台命令: ShellInput 增 background 参数; 新增 BashResultInput(后台结果查询) — 商量-2026-11-13
# 2026-11-13 商量 - 改名: BashResultInput 改名 TaskQueryInput, 配合工具 bash_result→task_query 通用化
# 2026-11-13 商量 - 再改名: TaskQueryInput 改名 BgTaskQueryInput, 配合工具 task_query→bg_task_query 与计划任务区分
# 2026-11-21 小欧 - 后台查询 schema 类再改名(名称不带下划线), 配合工具名同步
# 2026-11-21 小欧 - 删除后台查询 schema 类: 对应工具一并删除(完成通知已覆盖后台结果,
#   查询能力仅剩"读内存注册表"一条不可替代, 北京老陈定案删)
# 2026-12-02 小沈 - ToolSearchInput: 增 limit 字段(1-10,默认10), 配合 searchtool 增 limit 参数落地。
#   仅改函数签名不加此字段则 limit 不暴露给 LLM(入参 schema 由本 Pydantic 模型驱动), 故必须同步。
#   description 写明"仅约束分数填充名额、分类代表全保留故实际返回可能略超 limit", 避免被误解为硬截断。
"""
FUNDAMENTAL Schema - 基础工具参数模型

【Schema Docstring 规范】小健 2026-06-18
一般情况下，严禁给Schema类加docstring。
仅在以下情况可以添加：
1. 函数使用过于复杂，需要详细说明
2. 多action的tool，需要说明不同action的用法
3. 添加的是tool描述的增强信息，不是冗余信息

禁止：
- 重复register.py中的描述
- 添加过于冗长的说明
- 添加与参数无关的内容

示例：query_calendar有多个使用方式，适合添加docstring说明
"""
# Merged schema - 小欧 2026-06-18

from typing import Literal, Optional

from pydantic import BaseModel, Field

#分词按"词不拆字": 中文词组整体匹配(如"定时"不再拆成'定'+'时'), 保证多类型关键词各按词组精准命中;

class ToolSearchInput(BaseModel):
    """当工具列表无可用工具,可用本工具搜索备用工具, 关键词为工具或者类型的名称

【工具关键词】
- 网络类→"HTTP请求" / "下载" / "端口"
- 文档类→"PDF" / "Excel" / "Word" / "PPT" / "压缩" / "解压" / "表格" / "图片" / "媒体" / "音视频"
- 桌面→"窗口" / "鼠标" / "键盘" / "截图" / "剪贴板" / "输入法"
- 数据分析→"统计" / "图表" / "SQL" / "数据库"
- 系统类→"系统信息" / "事件日志" / "计划任务" / "找命令"
- 时间类→"时间" / "提醒" / "节日"
- 注册表→"注册表"
【禁用词(系统无对应工具,搜了必定零命中,勿用)】
进程 病毒 杀毒 邮件 微信 QQ 天气 翻译 上传 git github 爬虫 SSH 远程 笔记 待办 闹钟
关机 重启 录屏 声音 音量 蓝牙 打印 截屏 云盘 日历 代理 看图 图像 照片
【易错对照】截屏→截图(有) | 上传→下载(有) | 看图→图片(有) | 进程→无进程管理工具,进程类需求用bash。
 结果最多返回10个工具; 完全无命中/纯符号查询返回"未匹配到工具"提示并建议换词, 不注入任何分类。
 支持一次搜索多个类型的词, 命中的分类就自动注入该分类的全部工具。
"""
    query: str = Field(..., description="备用工具的关键词,1-3个词即可,可混搜多个类型(如'网络 文档')")
    limit: int = Field(default=10, ge=1, le=10, description="建议返回的工具数量,1-10(默认10)。仅约束分数填充名额:每个命中分类至少保留1个代表,故实际返回可能略超limit")


class TimeNowInput(BaseModel):
    pass


class SendNotificationInput(BaseModel):
    title: str = Field(
        ..., description="通知标题"
    )
    message: str = Field(
        ..., description="通知正文"
    )
    duration: int = Field(
        default=5,
        description="通知显示时长(秒)"
    )


class ShellInput(BaseModel):
    """Shell命令执行 - 语法翻译、安全检查、编码处理

    【语法注意事项-ps7/ps5】
    - ps7: 原生支持 && 和 || 链式操作
    - ps5: 不支持 &&/||, 引擎自动翻译: &&→; if ($?) { cmd2 }, ||→; if (-not $?) { cmd2 }
    - 管道变量用 $_.Property 形式, 注意下划线不要遗漏

    【语法注意事项-cmd】
    - 环境变量引用用 %variable% 形式;支持 && 串联多命令

    【语法注意事项-bash】
    - 路径分隔符用正斜杠/, 不是反斜杠\\
    - 环境变量引用用 $VAR 形式
    - 支持 && 和 || 串联多命令

    【Windows命令弃用提醒】
    - wmic: Windows 10/11 已弃用, 使用 Get-CimInstance 替代
    - w32tm: 如果不可用 使用 [DateTime]::Now 替代

    【安全检查】分级安全检查:
    - HIGH风险(拒绝): 递归删除、格式化、关机等
    - MEDIUM风险(警告): 其他危险命令

    【编码处理】
    - 中文命令/路径直接使用, 无需额外编码设置

    【返回值结构】
    - stdout: 标准输出内容
    - stderr: 标准错误内容
    - returncode: 退出码(0=成功)
    - shell_type: 实际使用的shell类型
    """
    command: str = Field(
        ..., description="命令字符串。多个命令用;分隔。注意:本机Python解释器命令为python,禁止使用python3。"
                         "Windows命令注意: wmic已弃用, 如果w32tm服务不可用, 推荐使用PowerShell 7 (Get-CimInstance/Get-Counter) 替代"
    )
    shell_type: Optional[Literal["ps7", "ps5", "cmd", "bash"]] = Field(
        default="ps7",
        description="命令解释器: ps7=PowerShell 7+(推荐/默认), ps5=PowerShell 5.1, cmd=cmd.exe, bash=Git Bash/WSL"
    )
    timeout: Optional[int] = Field(
        default=None, ge=1, le=600,
        description="超时时间(秒);上限10分钟。不传: 前台默认60秒, 后台无超时(显式传则生效)"
    )
    cwd: Optional[str] = Field(
        default=None, description="需要在特定目录下执行命令的工作目录(绝对路径).不设置则使用当前目录"
    )
    success_codes: Optional[list[int]] = Field(
        default=None,
        description="额外视为成功的退出码(0始终算成功,无需列出)。"
               "当命令用非零退出码表达业务结果(如校验工具返回1=有问题)时,"
               "在此追加如[1,2]防止被误判为执行失败。不传则只认0。"
    )
    background: bool = Field(
        default=False,
        description="后台运行命令并立即返回(适合dev server/长构建), 无需在末尾加&。"
                    "返回的只是启动结果(shell_id/输出文件), 不代表命令已成功;"
                    "成败看之后的完成通知(含退出码与输出尾部)。"
                    "完成会自动收到通知并继续处理, 不要轮询等待。"
                    "后台命令默认无超时, 显式传timeout则生效。"
    )


__all__ = [
    "ToolSearchInput",
    "TimeNowInput",
    "SendNotificationInput",
    "ShellInput",
]

