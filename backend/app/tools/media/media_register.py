# -*- coding: utf-8 -*-
"""媒体生成工具注册点(generate_image / generate_video) — 小欧 2026-11-20

模板参照 agent_register.py: 分类 MEDIA, 扁平 input_model, 一句路由描述。
编辑历史: 2026-11-20 小欧 工具描述同步 image 参数支持本地路径/attachment_id(后端转data URI), 明确引导 LLM 从会话 attachments 目录取上传图的路径做 i2i 编辑。
编辑历史: 2026-11-20 小欧 话术审查整改: 两工具描述消除含糊与矛盾 —— 明确 mode/image 如何决定 t2i/i2i、t2v/i2v; image 四种来源与 schema 对齐;
  model 只列本模态模型避免传错; 产物展示区分公网URL(markdown)与本地附件(不用markdown, 会401), 消除与 llm_data.summary 的冲突; 纯话术改动零行为变更。
编辑历史: 2026-11-20 小欧 按厂商文档补全生图全能力: generate_image 描述加 images 多图合成、size 档位、ratio 宽高比, examples 补多图合成示例 — 小欧-2026-11-20
编辑历史: 2026-11-20 小欧 生成工具回归通用 tool 行: 移除 hide_from_steps 隐藏, 让 action/observation 按其他 tool 同款通道下发(工具名/浮层参数/状态/耗时/结果), 前端产出物另由 artifacts 专用卡片呈现; 多轮多张每次调用各自成行 — 小欧-2026-11-20
编辑历史: 2026-11-21 小欧 三堂会审整改: 两工具描述的产物展示口径与实现对齐 —— 产物由前端卡片呈现(data 的 url/file_path),
  原"在回复里原样输出 markdown ![](url)"已无实现依据且与 llm_data.summary(只报结果)冲突, 改为禁止粘贴 URL/markdown — 小欧-2026-11-21
"""
from app.logger import logger
from app.tools.media.generate_image import generate_image
from app.tools.media.generate_video import generate_video
from app.tools.media.media_schema import GenerateImageInput, GenerateVideoInput
from app.tools.registry import tool_registry
from app.tools.tool_types import ToolCategory

MEDIA_TOOL_DESCRIPTIONS = {
    # 2026-12-02 小沈 P1-1 描述归位: 能力详情主体迁到 GenerateImageInput 类 docstring(入检索索引), register 仅留一句话路由。
    "generate_image": (
        "适用: 用户要求生成/画一张图片, 或基于已有图片编辑(改色/换风格等)时。"
        "模式(文生图/图生图/多图合成)由参考图决定, 模型与参数详见 schema。"
    ),
    # 2026-12-02 小沈 P1-1 描述归位: 能力详情主体迁到 GenerateVideoInput 类 docstring(入检索索引), register 仅留一句话路由。
    "generate_video": (
        "适用: 用户要求生成/制作视频、让图动起来、按首/尾帧控制、或多模态参考生成时。"
        "异步任务常需数分钟, 勿中途重复提交(会重复扣费); 模式(t2v/keyframe/reference)与参数详见 schema。"
    ),
}

MEDIA_INPUT_MODELS = {
    "generate_image": GenerateImageInput,
    "generate_video": GenerateVideoInput,
}

MEDIA_TOOL_EXAMPLES = {
    "generate_image": [
        {
            "prompt": "一只戴墨镜的猫坐在沙滩上, 夕阳西下, 写实风格",
            "model": "agnes-image-2.1-flash",
        },
        {
            "prompt": "把图片主色调改成蓝色",
            "image": "会话 attachments 目录下用户上传图的本地路径",
            "model": "agnes-image-2.1-flash",
        },
        {
            "prompt": "以第一张图为主角、第二张图为产品参考, 生成电影级海报, 保留角色身份与产品外形",
            "images": ["会话 attachments 目录下角色图的本地路径", "会话 attachments 目录下产品图的本地路径"],
            "size": "2K",
            "ratio": "16:9",
            "model": "agnes-image-2.1-flash",
        },
    ],
    "generate_video": [
        {
            "prompt": "一个红色圆点在白色背景上缓慢移动",
            "model": "agnes-video-2.5-flash",
            "mode": "t2v",
        },
        {
            "prompt": "以 <Picture 1> 的角色和画风为参考, 在花田中自然奔跑",
            "image": "会话 attachments 目录下用户上传图的本地路径",
            "model": "agnes-video-2.5-flash",
            "mode": "reference",
        },
        {
            "prompt": "从首帧姿态自然转身走向窗边, 平滑过渡到尾帧构图",
            "first_frame": "会话 attachments 目录下首帧图的本地路径",
            "last_frame": "会话 attachments 目录下尾帧图的本地路径",
            "model": "agnes-video-2.5",
            "mode": "keyframe",
        },
    ],
}


def _register_media_tools():
    """注册 generate_image/generate_video 两个媒体生成工具 — 小欧 2026-11-20"""
    tool_methods = {"generate_image": generate_image, "generate_video": generate_video}
    # 走注册表默认可见: action/observation 与其他 tool 同款下发(工具名/浮层参数/状态/耗时/结果),
    #   产物另由前端 artifacts 专用卡片呈现; 多轮多张每次调用各自成行 — 小欧-2026-11-20
    for name, method in tool_methods.items():
        tool_registry.register(
            name=name,
            description=MEDIA_TOOL_DESCRIPTIONS.get(name, ""),
            category=ToolCategory.MEDIA,
            implementation=method,
            version="1.0.0",
            input_model=MEDIA_INPUT_MODELS.get(name),
            examples=MEDIA_TOOL_EXAMPLES.get(name, []),
        )
        logger.debug(f"[media_register] 已注册工具: {name}")


__all__ = ["_register_media_tools"]
