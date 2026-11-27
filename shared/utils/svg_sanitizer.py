"""
SVG 清理和验证工具
用于安全地处理 SVG 文件，防止 XSS 攻击

解析前的统一安全检查（非空 / 1 MiB / 拒绝 DOCTYPE 与 ENTITY / 根元素必须是 <svg>）
由 :mod:`shared.utils.svg_security` 提供，与上传入口那条 SVG 路径共用同一份实现。
"""
import re
from collections import Counter
from xml.etree import ElementTree as ET

from shared.utils.svg_security import (
    MAX_SVG_BYTES,
    SVG_NS,
    parse_svg_document,
)

# 允许的 SVG 标签
ALLOWED_SVG_TAGS = {
    'svg', 'g', 'path', 'circle', 'rect', 'ellipse', 'line', 'polyline', 'polygon',
    'text', 'tspan', 'textPath', 'defs', 'clipPath', 'mask', 'pattern', 'symbol',
    'use', 'image', 'foreignObject', 'desc', 'title', 'metadata',
    'linearGradient', 'radialGradient', 'stop', 'filter', 'feGaussianBlur',
    'feOffset', 'feBlend', 'feColorMatrix', 'feComponentTransfer',
    'feComposite', 'feConvolveMatrix', 'feDiffuseLighting',
    'feDisplacementMap', 'feFlood', 'feMerge', 'feMorphology',
    'feSpecularLighting', 'feTile', 'feTurbulence', 'feDistantLight',
    'fePointLight', 'feSpotLight', 'animate', 'animateTransform',
    'animateMotion', 'mpath', 'set', 'view', 'style'
}

# 允许的 SVG 属性
ALLOWED_SVG_ATTRS = {
    # 通用属性
    'id', 'class', 'style', 'transform', 'fill', 'stroke', 'stroke-width',
    'opacity', 'fill-opacity', 'stroke-opacity', 'clip-path', 'mask',
    'filter', 'x', 'y', 'width', 'height', 'viewBox', 'preserveAspectRatio',
    'xmlns', 'version',
    
    # 形状属性
    'cx', 'cy', 'r', 'rx', 'ry', 'x1', 'y1', 'x2', 'y2', 'points', 'd',
    
    # 文本属性
    'font-family', 'font-size', 'font-weight', 'text-anchor', 'dx', 'dy',
    'rotate', 'textLength', 'lengthAdjust',
    
    # 渐变属性
    'offset', 'stop-color', 'stop-opacity',
    
    # 图像属性
    'href', 'xlink:href',
    
    # 动画属性
    'attributeName', 'from', 'to', 'dur', 'repeatCount', 'begin',
    
    # 其他
    'display', 'visibility', 'overflow'
}

# 危险的标签（必须移除）
DANGEROUS_TAGS = {
    'script', 'style', 'foreignobject',  # foreignObject 可能包含 HTML
}

# 危险的属性（必须移除）
DANGEROUS_ATTR_PATTERNS = [
    re.compile(r'^on\w+$', re.IGNORECASE),  # onclick, onerror 等事件处理器
    re.compile(r'^javascript:', re.IGNORECASE),  # javascript: URL
    re.compile(r'^data:', re.IGNORECASE),  # data: URL (可能被滥用)
    re.compile(r'^vbscript:', re.IGNORECASE),  # vbscript: URL
]


def sanitize_svg(svg_content: str) -> str:
    """
    清理 SVG 内容，移除潜在的危险元素和属性
    
    Args:
        svg_content: 原始 SVG 内容
        
    Returns:
        清理后的 SVG 内容
        
    Raises:
        ValueError: 如果 SVG 格式无效或包含无法清理的危险内容
    """
    # 统一的解析前检查：非空 / 大小上限 / DOCTYPE-ENTITY 拒绝 / 根元素必须是 <svg>。
    # 原先本函数直接 ET.fromstring，于是「媒体库这条路径」完全不做 DOCTYPE 拒绝，
    # 而上传入口那条做了 —— 同一个公网入口的安全能力缺一半。
    root = parse_svg_document(svg_content)

    # 递归清理元素
    _clean_element(root)

    # 无前缀序列化：不注册默认命名空间时 ElementTree 会生成 `ns0:svg`、`ns0:rect`，
    # 虽然是合法 XML，但浏览器按 unrecognized element 处理 → 清洗后的 SVG 直接渲染不出来。
    # （上传入口那条路径一直有这一步，媒体库这条漏了。）
    ET.register_namespace('', SVG_NS)
    ET.register_namespace('xlink', 'http://www.w3.org/1999/xlink')

    # 序列化回字符串
    cleaned_svg = ET.tostring(root, encoding='unicode', xml_declaration=False)
    
    # 添加 XML 声明
    if not cleaned_svg.startswith('<?xml'):
        cleaned_svg = '<?xml version="1.0" encoding="UTF-8"?>\n' + cleaned_svg
    
    return cleaned_svg


def _clean_element(element: ET.Element):
    """
    递归清理 SVG 元素及其子元素

    注意：标准库 ElementTree 不支持 getparent()，
    因此采用"父级检查子级"的策略来移除危险标签。
    """
    # 先处理子元素：在父级层面检查并移除危险标签
    for child in list(element):
        child_tag = child.tag.lower()
        # 移除命名空间前缀
        if '}' in child_tag:
            child_tag = child_tag.split('}', 1)[1]

        if child_tag in DANGEROUS_TAGS:
            # 直接在当前父元素上移除危险子元素
            element.remove(child)
        elif child_tag not in ALLOWED_SVG_TAGS and child_tag != 'svg':
            # 不允许的标签：移除但保留子元素（提升到当前层级）
            for grandchild in list(child):
                element.insert(list(element).index(child), grandchild)
            element.remove(child)
        else:
            # 允许的标签：递归清理
            _clean_element(child)

    # 清理当前元素的属性
    tag = element.tag.lower()
    if '}' in tag:
        tag = tag.split('}', 1)[1]
    attrs_to_remove = []
    for attr_name, attr_value in element.attrib.items():
        # 移除命名空间前缀
        clean_attr_name = attr_name
        if '}' in clean_attr_name:
            clean_attr_name = clean_attr_name.split('}', 1)[1]
        
        # 检查是否是危险属性
        is_dangerous = False
        
        # 检查属性名是否匹配危险模式
        for pattern in DANGEROUS_ATTR_PATTERNS:
            if pattern.match(clean_attr_name):
                is_dangerous = True
                break
        
        # 检查属性值是否包含危险内容
        if not is_dangerous:
            value_lower = attr_value.lower().strip()
            if any(pattern.match(value_lower) for pattern in DANGEROUS_ATTR_PATTERNS):
                is_dangerous = True
        
        # 检查是否在允许的属性列表中
        if not is_dangerous and clean_attr_name not in ALLOWED_SVG_ATTRS:
            # 允许一些常见的自定义属性（以 data- 开头）
            if not clean_attr_name.startswith('data-'):
                is_dangerous = True
        
        if is_dangerous:
            attrs_to_remove.append(attr_name)
    
    # 移除危险属性
    for attr_name in attrs_to_remove:
        del element.attrib[attr_name]
    
    # 递归清理子元素
    for child in list(element):
        _clean_element(child)


def validate_svg(svg_content: str) -> dict:
    """
    验证 SVG 文件并提取元数据
    
    Args:
        svg_content: SVG 内容
        
    Returns:
        包含 SVG 元数据的字典
    """
    try:
        root = ET.fromstring(svg_content.encode('utf-8'))
    except ET.ParseError as e:
        raise ValueError(f"SVG 格式无效: {str(e)}")
    
    # 提取基本信息
    metadata = {
        'width': root.get('width'),
        'height': root.get('height'),
        'viewBox': root.get('viewBox'),
    }
    
    # 解析 viewBox
    if metadata['viewBox']:
        try:
            parts = metadata['viewBox'].split()
            if len(parts) == 4:
                metadata['viewBox_parsed'] = {
                    'x': float(parts[0]),
                    'y': float(parts[1]),
                    'width': float(parts[2]),
                    'height': float(parts[3])
                }
        except (ValueError, IndexError):
            pass
    
    # 统计元素数量
    element_count = Counter()
    for elem in root.iter():
        tag = elem.tag
        if '}' in tag:
            tag = tag.split('}', 1)[1]
        element_count[tag] += 1
    
    metadata['element_count'] = element_count
    metadata['total_elements'] = sum(element_count.values())
    
    return metadata


def optimize_svg(svg_content: str) -> str:
    """
    优化 SVG 文件（基础版本）
    
    Args:
        svg_content: SVG 内容
        
    Returns:
        优化后的 SVG 内容
    """
    try:
        root = ET.fromstring(svg_content.encode('utf-8'))
    except ET.ParseError:
        return svg_content
    
    # 移除注释（ElementTree 不保留注释，所以不需要特别处理）
    
    # 移除不必要的空白
    def remove_whitespace(elem):
        """递归移除文本节点中的多余空白"""
        if elem.text:
            elem.text = elem.text.strip()
        if elem.tail:
            elem.tail = elem.tail.strip()
        for child in elem:
            remove_whitespace(child)
    
    remove_whitespace(root)
    
    # 序列化（不带缩进以减小文件大小）
    optimized = ET.tostring(root, encoding='unicode', xml_declaration=False)
    
    # 添加 XML 声明
    if not optimized.startswith('<?xml'):
        optimized = '<?xml version="1.0" encoding="UTF-8"?>' + optimized
    
    return optimized
