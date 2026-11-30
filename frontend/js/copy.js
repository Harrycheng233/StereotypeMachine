// Presentation-only translations. Backend errors and verified algorithms stay unchanged.
const diagnostics = new Map([
  ['未找到完整编码外框，请对准屏幕并保留四周白边', 'No complete pattern border found. Keep the entire border and white margin in view.'],
  ['图像模糊，请稳住设备并调整拍摄距离后重扫', 'The image is blurred. Hold the scanner steady, adjust the distance, and scan again.'],
  ['数据单元不确定，可能有反光或刷新条纹，请调整角度后重扫', 'Uncertain data cells. Reduce glare or refresh banding, adjust the angle, and scan again.'],
  ['发现多个有效编码或方向不唯一，请只拍摄一个编码', 'Multiple patterns or ambiguous orientation. Capture one pattern only.'],
  ['图像为空或超过 5 MB', 'The image is empty or exceeds 5 MB.'],
  ['需要不超过 1200 万像素的 JPEG', 'A JPEG image of at most 12 megapixels is required.'],
  ['图像无效，需要 JPEG 照片', 'Invalid image. A JPEG photograph is required.'],
  ['JPEG 无法解码', 'The JPEG image could not be decoded.'],
  ['设备通信中，请稍后重试', 'The scanner is busy. Please try again shortly.'],
  ['设备正忙，请稍后再生成编码', 'The scanner is busy. Please try again shortly.'],
  ['尚未扫描', 'No scan is available yet.'],
  ['尚无已获取的扫描照片', 'No scan photograph has been received.'],
  ['暂无此调试图像', 'No diagnostic image is available.'],
  ['实体设备模式禁止模拟答案', 'Mock input is disabled in physical device mode.'],
  ['请先完成问卷并进入等待扫描', 'Complete the questionnaire and wait for inspection first.'],
  ['当前会话不能进入等待扫描，请开始新问卷', 'This session cannot begin inspection. Start a new assessment.'],
  ['编码需要八位 0/1', 'The pattern requires exactly eight binary digits.'],
  ['需要八位 0/1 字符串', 'Exactly eight binary digits are required.'],
  ['JPEG 损坏或无效', 'The JPEG image is damaged or invalid.'],
  ['设备返回的不是 JPEG', 'The scanner did not return a JPEG image.'],
  ['设备状态格式无效', 'The scanner returned an invalid status response.'],
  ['下载期间扫描计数变化，等待下一轮获取最新照片', 'The scan counter changed during transfer. Waiting for the latest photograph.'],
  ['JPEG 最大 5 MB', 'The JPEG file must not exceed 5 MB.'],
]);
export function diagnosticText(value) {
  if (typeof value !== 'string') return 'The operation could not be completed. Please retry.';
  if (diagnostics.has(value)) return diagnostics.get(value);
  if (value.startsWith('设备请求失败：')) return `Scanner request failed: ${value.split('：')[1]}`;
  if (/[\u3400-\u9fff]/u.test(value)) return 'The operation could not be completed. Please retry.';
  return value;
}
export function englishData(value) {
  if (typeof value === 'string') return diagnosticText(value);
  if (Array.isArray(value)) return value.map(englishData);
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, englishData(item)]));
  return value;
}
