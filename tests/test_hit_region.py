import main


def test_missing_rects_fails_open_to_full_window():
    parts = main.hit_region_parts(520, 680, 2.0, [], None)
    assert parts == [(0, 0, 520, 680, 0)]


def test_ui_rect_uses_dpi_padding_and_clamps_to_client():
    rects = [(10, 10, 100, 50, 'ui', 22, 16)]
    parts = main.hit_region_parts(520, 680, 2.0, rects, None)
    # 四条边缘缩放热区 + 面板区域
    assert len(parts) == 5
    assert (0, 0, 264, 164, 76) in parts


def test_whale_mask_is_dilated_by_one_cell():
    bits = [0] * 16
    bits[2 * 4 + 2] = 1
    mask = (4, 4, bytes(bits))
    rects = [(100, 100, 64, 64, 'whale', None, None)]
    parts = main.hit_region_parts(520, 680, 2.0, rects, mask)
    # 源格 (2,2) 向周围扩一格，覆盖 CSS 116..164，物理像素 232..328。
    assert (232, 232, 328, 328, 0) in parts


def test_whale_without_mask_keeps_generous_fallback_shape():
    rects = [(100, 100, 64, 64, 'whale', None, None)]
    parts = main.hit_region_parts(520, 680, 2.0, rects, None)
    # 边缘四条 + 角色兜底圆角矩形
    assert len(parts) == 5
    whale = parts[-1]
    assert whale[0] < 200 and whale[1] < 200
    assert whale[2] > 328 and whale[3] > 328
    assert whale[4] > 0


def test_invalid_content_falls_back_to_full_window():
    rects = [(-1000, -1000, 1, 1, 'ui', 0, 0)]
    parts = main.hit_region_parts(520, 680, 2.0, rects, None)
    assert (0, 0, 520, 680, 0) in parts
