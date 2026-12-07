import { createContext, useContext } from 'react'
import { LS } from './ui'

export type Lang = 'en' | 'zh' | 'ja'
export const LANGS: { id: Lang; name: string }[] = [{ id: 'en', name: 'English' }, { id: 'zh', name: '简体中文' }, { id: 'ja', name: '日本語' }]

export type Settings = {
  lang: Lang; theme: 'system' | 'light' | 'dark'; size: 's' | 'm' | 'l'; width: 'narrow' | 'normal' | 'wide'
  sendKey: 'enter' | 'mod'; showScore: boolean; showPanel: boolean; precOpen: number
}
export const DEFAULTS: Settings = { lang: 'en', theme: 'system', size: 'm', width: 'normal', sendKey: 'enter', showScore: true, showPanel: true, precOpen: 2 }
export const detectLang = (): Lang => { const n = (navigator.language || 'en').toLowerCase(); return n.startsWith('zh') ? 'zh' : n.startsWith('ja') ? 'ja' : 'en' }
export const loadSettings = (): Settings => ({ ...DEFAULTS, lang: detectLang(), ...(LS.get('rd.settings') || {}) })

type Dict = Record<string, string>
const en: Dict = {
  greeting: 'What did the reviewer say?',
  phReview: 'Paste the reviewer’s comment', 
  revisedDraft: 'Revised draft reply', reviewLabel: 'Reviewer comment', send: 'Send', stop: 'Stop', newChat: 'New chat',
  today: 'Today', prev7: 'Previous 7 days', older: 'Older', 
  openSide: 'Open sidebar', closeSide: 'Close sidebar', delChat: 'Delete chat', delConfirm: 'Delete this chat?', delYes: 'Delete', cancel: 'Cancel', settings: 'Settings',
  searchChats: 'Search chats', noChats: 'No chat matches.', rename: 'Rename', delSure: 'Confirm delete', chatMenu: 'Chat options',
  stopped: 'Stopped.', failed: 'Something went wrong: {e}', retry: 'Retry',
  diag: 'Response Verification', band_low: "Hard to move", band_mid: "Average", band_high: "Open to change", st_resolved: "Addressed", st_partial: "Partial", st_unresolved: "Unaddressed", f_vague_promise: "promise only", f_points_to_section: "only points to a section", f_no_numbers: "no numbers", f_defensive: "defensive", f_no_new_baseline: "requested experiment missing", dQuote: "Where your draft answers it", dNoQuote: "No passage in your draft answers this.", dFailed: "The diagnosis could not be computed for this run.",
  noGaps: 'No coverage gaps found in this draft.', 
  stRaised: 'Score raised', stKept: 'Score kept', stLowered: 'Score lowered', viewReview: 'Read the reviewer’s full review', hideReview: 'Hide the full review', viewThread: 'Read the full reply and discussion', hideThread: 'Hide the discussion', loadFail: 'Could not load the original text right now.', noThread: 'No replies recorded under this review.', finalRating: 'Final recorded rating', who_authors: 'Authors', who_reviewer: 'Reviewer', who_ac: 'Area chair', who_other: 'Other', allN: 'All {n}', showMore2: 'Show {n} more', precedents: 'Precedents', showMore: "Show {n} more", showFewer: 'Show fewer',
  moves: 'Moves', openreview: 'OpenReview',
  holds: 'Hold', softens: 'Soften', na: 'n/a', more: 'more', less: 'less',
  skeptic: 'Rigor reviewer', pragmatist: 'Responsiveness reviewer', bigpicture: 'Contribution reviewer',
  searchModels: 'Search models', searchN: 'Search {n} models', noModel: 'No model matches.', notRunning: 'not running', recent: 'Recent', starred: 'Starred',
  star: 'Star', unstar: 'Unstar', moreN: '{n} more. Keep typing to narrow it down.', useAsId: 'Use “{m}” as the model id',
  connect: 'Connect an endpoint', changeEp: 'Change endpoint', chooseModel: 'Choose a model', model: 'Model',
  epTitle: 'Connect an endpoint', epDesc: 'Any OpenAI-compatible server. Its model list fills the search.', back: 'Back',
  baseUrl: 'Base URL', apiKey: 'API key', apiKeyPh: 'Optional for local servers', remember: 'Remember the key in this browser', show: 'Show', hide: 'Hide',
  fetchModels: 'Fetch models', fetching: 'Fetching…', typeId: 'I will type the model id instead', needUrl: 'Enter a base URL first.',
  noList: 'The endpoint lists no models. Type a model id in the search box instead.', unreachable: 'Could not reach the endpoint: {e}', found: '{n} models found.',
  stSettings: 'Settings', general: 'General', appearance: 'Appearance', chat: 'Chat', data: 'Data', shortcuts: 'Shortcuts', about: 'About',
  language: 'Language', 
  theme: 'Theme', themeSystem: 'System', themeLight: 'Light', themeDark: 'Dark',
  fontSize: 'Text size', sizeS: 'Small', sizeM: 'Medium', sizeL: 'Large', width: 'Content width', wNarrow: 'Narrow', wNormal: 'Standard', wWide: 'Wide',
  sendKey: 'Send with', sendEnter: 'Enter (Shift+Enter for a new line)', sendMod: 'Ctrl/Cmd+Enter (Enter for a new line)',
  showPanel: 'Show review simulation', 
  precOpen: 'Precedents shown at first', exportAll: 'Export all chats', exportMd: 'Export as Markdown',
  clearChats: 'Delete all chats', clearKey: 'Forget saved API key', done2: 'Done',
  sc_send: 'Send', sc_nl: 'New line', sc_new: 'New chat', sc_side: 'Toggle sidebar', sc_model: 'Choose model', sc_concern: 'Jump to concern (1–9)', sc_close: 'Close a panel',
  aboutText: 'Rebuttal Dojo is a research system demonstration. It finds how authors answered similar concerns in accepted papers and flags coverage gaps in your draft. It never writes your reply.',
  editRerun: 'Edit and re-run', addKey: 'Add API key', keyHint: 'This endpoint needs an API key to run a model. Listing models is public, running one is not.', keyWarn: 'Model list loaded. Running a model here needs an API key.', version: 'Version', copied: 'Copied', copy: 'Copy', exportChat: 'Export chat', scrollDown: 'Latest',
  yesterday: "Yesterday", phFollow: "Paste a revised draft", draftPh: "Paste your draft reply", draftReply: "Rebuttal draft", panel: 'Review Simulation', hold: '{h} of {m} hold', stillHold: '{h} of {m} hold', dRate: 'Historical raise rate {p}%', dCoverMain: "{r} of {n} addressed", dHasSubst: 'Substantive reply', dNoSubst: "No better than a thank-you", vs_better: "Stronger than last draft", vs_even: "About the same as last draft", vs_worse: "Weaker than last draft", refN: 'Precedent {n}', stUnknown: "No score record", viewSource: "Source", hideSource: "Hide", showScore: 'Show response verification', showScoreD: "", showPanelD: "", exportD: "", clearKeyD: "", clearChatsD: "This cannot be undone.", s1: "Reading the review", s2: 'Retrieving precedents', s3: 'Simulating reviews', s4: 'Verifying the draft',
  keyTitle: 'Your OpenRouter API key', keyText: 'Runs are billed to your own key. It stays in this browser and is sent only with your requests.', keySave: 'Save', keyGet: 'Get a key from OpenRouter',
  metaReview: 'Meta-review',
  draftN: "Draft {n}",
}
const zh: Dict = {
  greeting: '审稿人说了什么？',
  phReview: '粘贴审稿人的意见', 
  revisedDraft: '修改后的回复草稿', reviewLabel: '审稿意见', send: '发送', stop: '停止', newChat: '新对话',
  today: '今天', prev7: '过去 7 天', older: '更早', 
  openSide: '打开侧栏', closeSide: '收起侧栏', delChat: '删除对话', delConfirm: '删除这个对话？', delYes: '删除', cancel: '取消', settings: '设置',
  searchChats: '搜索对话', noChats: '没有匹配的对话。', rename: '重命名', delSure: '确认删除', chatMenu: '对话操作',
  stopped: '已停止。', failed: '出错了：{e}', retry: '重试',
  diag: '回应核验', band_low: "偏难说动", band_mid: "一般", band_high: "有松动空间", st_resolved: "已回应", st_partial: "部分回应", st_unresolved: "未回应", f_vague_promise: "只有承诺", f_points_to_section: "只让人去看某节", f_no_numbers: "没给数字", f_defensive: "语气防御", f_no_new_baseline: "要的实验没补", dQuote: "你草稿里回应它的原话", dNoQuote: "草稿里没有回应这条的段落。", dFailed: "这次没能算出诊断。",
  noGaps: '这份草稿没有发现覆盖缺口。', 
  stRaised: '上调了分数', stKept: '维持原分', stLowered: '下调了分数', viewReview: '查看这位审稿人的全部意见', hideReview: '收起全部意见', viewThread: '查看作者的完整回复和后续讨论', hideThread: '收起讨论', loadFail: '原文暂时取不到。', noThread: '这份审稿下面没有记录到回复。', finalRating: '记录里的最终评分', who_authors: '作者', who_reviewer: '审稿人', who_ac: '领域主席', who_other: '其他', allN: '全部 {n} 条', showMore2: '再显示 {n} 条', precedents: '先例', showMore: "再显示 {n} 条", showFewer: '收起',
  moves: '策略', openreview: 'OpenReview',
  holds: '坚持', softens: '松动', na: '无', more: '展开', less: '收起',
  skeptic: '严谨性审稿人', pragmatist: '回应性审稿人', bigpicture: '贡献审稿人',
  searchModels: '搜索模型', searchN: '在 {n} 个模型中搜索', noModel: '没有匹配的模型。', notRunning: '未运行', recent: '最近使用', starred: '已收藏',
  star: '收藏', unstar: '取消收藏', moreN: '还有 {n} 个，继续输入以缩小范围。', useAsId: '把“{m}”当作模型 ID 使用',
  connect: '连接端点', changeEp: '更换端点', chooseModel: '选择模型', model: '模型',
  epTitle: '连接端点', epDesc: '任何兼容 OpenAI 接口的服务。它的模型列表会出现在搜索里。', back: '返回',
  baseUrl: '接口地址', apiKey: 'API 密钥', apiKeyPh: '本地服务可留空', remember: '在此浏览器中记住密钥', show: '显示', hide: '隐藏',
  fetchModels: '获取模型列表', fetching: '获取中…', typeId: '我自己输入模型 ID', needUrl: '请先填写接口地址。',
  noList: '该端点没有列出模型，请在搜索框里直接输入模型 ID。', unreachable: '无法连接该端点：{e}', found: '找到 {n} 个模型。',
  stSettings: '设置', general: '通用', appearance: '外观', chat: '对话', data: '数据', shortcuts: '快捷键', about: '关于',
  language: '语言', 
  theme: '主题', themeSystem: '跟随系统', themeLight: '浅色', themeDark: '深色',
  fontSize: '文字大小', sizeS: '小', sizeM: '中', sizeL: '大', width: '内容宽度', wNarrow: '窄', wNormal: '标准', wWide: '宽',
  sendKey: '发送方式', sendEnter: 'Enter 发送（Shift+Enter 换行）', sendMod: 'Ctrl/Cmd+Enter 发送（Enter 换行）',
  showPanel: '显示审稿模拟', 
  precOpen: '先例默认展开条数', exportAll: '导出全部对话', exportMd: '导出为 Markdown',
  clearChats: '删除全部对话', clearKey: '清除已保存的 API 密钥', done2: '完成',
  sc_send: '发送', sc_nl: '换行', sc_new: '新对话', sc_side: '开关侧栏', sc_model: '选择模型', sc_concern: '跳到第几条关切（1–9）', sc_close: '关闭面板',
  aboutText: 'Rebuttal Dojo 是一个研究系统演示。它检索已录用论文里的作者如何回应相似的审稿关切，并指出你草稿里的缺口，不会替你写回复。',
  editRerun: '编辑后重新分析', addKey: '添加 API 密钥', keyHint: '这个端点需要 API 密钥才能运行模型。列出模型是公开的，运行模型不是。', keyWarn: '模型列表已获取。在这里运行模型需要 API 密钥。', version: '版本', copied: '已复制', copy: '复制', exportChat: '导出对话', scrollDown: '回到最新',
  yesterday: "昨天", phFollow: "粘贴改过的草稿", draftPh: "粘贴你的回复草稿", draftReply: "回复草稿", panel: '审稿模拟', hold: "{m} 人中 {h} 人坚持", stillHold: "{m} 人中 {h} 人仍坚持", dRate: '历史提分率 {p}%', dCoverMain: "已回应 {r} / {n}", dHasSubst: '实质性回复', dNoSubst: "和客套话差不多", vs_better: "比上一版扎实", vs_even: "和上一版差不多", vs_worse: "不如上一版", refN: '先例 {n}', stUnknown: "分数无记录", viewSource: "原文", hideSource: "收起", showScore: '显示回应核验', showScoreD: "", showPanelD: "", exportD: "", clearKeyD: "", clearChatsD: "删除后无法恢复。", s1: "正在读审稿意见", s2: '检索先例', s3: '模拟审稿', s4: '核验草稿',
  'ex:Missing baselines': '缺强基线', 'ex:Small gain and clarity': '提升不显著', 'ex:Novelty challenge': '质疑创新性',
  keyTitle: '填入你的 OpenRouter 密钥', keyText: '费用记在你自己的密钥上。密钥只存在这个浏览器里，只随你的请求发送。', keySave: '保存', keyGet: '到 OpenRouter 获取密钥',
  metaReview: '元审稿意见',
  draftN: "第 {n} 版",
}
const ja: Dict = {
  greeting: 'レビュアーは何と言いましたか？',
  phReview: 'レビュアーのコメントを貼り付け', 
  revisedDraft: '修正した返信ドラフト', reviewLabel: 'レビューコメント', send: '送信', stop: '停止', newChat: '新しいチャット',
  today: '今日', prev7: '過去 7 日間', older: 'それ以前', 
  openSide: 'サイドバーを開く', closeSide: 'サイドバーを閉じる', delChat: 'チャットを削除', delConfirm: 'このチャットを削除しますか？', delYes: '削除', cancel: 'キャンセル', settings: '設定',
  searchChats: 'チャットを検索', noChats: '一致するチャットはありません。', rename: '名前を変更', delSure: '削除を確定', chatMenu: 'チャットの操作',
  stopped: '停止しました。', failed: 'エラーが発生しました: {e}', retry: '再試行',
  diag: '回答検証', band_low: "動かしにくい", band_mid: "平均的", band_high: "変わる余地あり", st_resolved: "回答済み", st_partial: "一部回答", st_unresolved: "未回答", f_vague_promise: "約束のみ", f_points_to_section: "節の参照のみ", f_no_numbers: "数値なし", f_defensive: "防御的", f_no_new_baseline: "求められた実験がない", dQuote: "ドラフトで対応している箇所", dNoQuote: "この指摘に答える箇所はドラフトにありません。", dFailed: "今回は診断を計算できませんでした。",
  noGaps: 'このドラフトに不足は見つかりませんでした。', 
  stRaised: 'スコア上昇', stKept: 'スコア維持', stLowered: 'スコア低下', viewReview: 'レビュー全文を読む', hideReview: 'レビュー全文を閉じる', viewThread: '著者の返信全文とやり取りを読む', hideThread: 'やり取りを閉じる', loadFail: '原文を今は取得できません。', noThread: 'このレビューへの返信は記録されていません。', finalRating: '記録上の最終評価', who_authors: '著者', who_reviewer: 'レビュアー', who_ac: 'エリアチェア', who_other: 'その他', allN: 'すべて {n}', showMore2: 'さらに {n} 件を表示', precedents: '先例', showMore: "さらに {n} 件表示", showFewer: '閉じる',
  moves: '戦略', openreview: 'OpenReview',
  holds: '維持', softens: '軟化', na: 'なし', more: '続き', less: '閉じる',
  skeptic: '厳密性レビュアー', pragmatist: '対応性レビュアー', bigpicture: '貢献レビュアー',
  searchModels: 'モデルを検索', searchN: '{n} 個のモデルを検索', noModel: '一致するモデルはありません。', notRunning: '停止中', recent: '最近', starred: 'お気に入り',
  star: 'お気に入りに追加', unstar: 'お気に入りを解除', moreN: 'ほか {n} 件。入力して絞り込んでください。', useAsId: '「{m}」をモデル ID として使用',
  connect: 'エンドポイントに接続', changeEp: 'エンドポイントを変更', chooseModel: 'モデルを選択', model: 'モデル',
  epTitle: 'エンドポイントに接続', epDesc: 'OpenAI 互換のサーバーなら何でも使えます。モデル一覧が検索に追加されます。', back: '戻る',
  baseUrl: 'ベース URL', apiKey: 'API キー', apiKeyPh: 'ローカルサーバーなら空で構いません', remember: 'このブラウザにキーを保存', show: '表示', hide: '非表示',
  fetchModels: 'モデル一覧を取得', fetching: '取得中…', typeId: 'モデル ID を直接入力する', needUrl: '先にベース URL を入力してください。',
  noList: 'このエンドポイントはモデルを返しませんでした。検索欄にモデル ID を入力してください。', unreachable: 'エンドポイントに接続できません: {e}', found: '{n} 個のモデルが見つかりました。',
  stSettings: '設定', general: '一般', appearance: '外観', chat: 'チャット', data: 'データ', shortcuts: 'ショートカット', about: 'このアプリについて',
  language: '言語', 
  theme: 'テーマ', themeSystem: 'システム', themeLight: 'ライト', themeDark: 'ダーク',
  fontSize: '文字サイズ', sizeS: '小', sizeM: '中', sizeL: '大', width: 'コンテンツ幅', wNarrow: '狭い', wNormal: '標準', wWide: '広い',
  sendKey: '送信キー', sendEnter: 'Enter で送信（Shift+Enter で改行）', sendMod: 'Ctrl/Cmd+Enter で送信（Enter で改行）',
  showPanel: '査読シミュレーションを表示', 
  precOpen: '最初に表示する先例数', exportAll: 'すべてのチャットを書き出す', exportMd: 'Markdown で書き出す',
  clearChats: 'すべてのチャットを削除', clearKey: '保存した API キーを削除', done2: '完了',
  sc_send: '送信', sc_nl: '改行', sc_new: '新しいチャット', sc_side: 'サイドバーの切替', sc_model: 'モデルを選択', sc_concern: '懸念へ移動（1–9）', sc_close: 'パネルを閉じる',
  aboutText: 'Rebuttal Dojo は研究用のシステムデモです。採択論文で著者が似た懸念にどう答えたかを探し、ドラフトの不足を指摘します。返信文は書きません。',
  editRerun: '編集して再実行', addKey: 'API キーを追加', keyHint: 'このエンドポイントでモデルを実行するには API キーが必要です。モデル一覧は公開ですが、実行は公開ではありません。', keyWarn: 'モデル一覧を取得しました。ここでモデルを実行するには API キーが必要です。', version: 'バージョン', copied: 'コピーしました', copy: 'コピー', exportChat: 'チャットを書き出す', scrollDown: '最新へ',
  yesterday: "昨日", phFollow: "修正したドラフトを貼り付け", draftPh: "返信ドラフトを貼り付け", draftReply: "返信ドラフト", panel: '査読シミュレーション', hold: "{m} 人中 {h} 人が維持", stillHold: "{m} 人中 {h} 人が依然維持", dRate: '過去の上昇率 {p}%', dCoverMain: "回答済み {r} / {n}", dHasSubst: '実質的な返信', dNoSubst: "お礼だけと同等", vs_better: "前より具体的", vs_even: "前と同程度", vs_worse: "前より劣る", refN: '先例 {n}', stUnknown: "スコア記録なし", viewSource: "原文", hideSource: "閉じる", showScore: '回答検証を表示', showScoreD: "", showPanelD: "", exportD: "", clearKeyD: "", clearChatsD: "元に戻せません。", s1: "レビューを読んでいます", s2: '先例を検索中', s3: '査読を模擬中', s4: '下書きを検証中',
  'ex:Missing baselines': '比較手法の不足', 'ex:Small gain and clarity': '改善が小さい', 'ex:Novelty challenge': '新規性への疑問',
  keyTitle: 'OpenRouter の API キー', keyText: '料金はご自身のキーに請求されます。キーはこのブラウザにだけ保存され、リクエストと一緒にのみ送信されます。', keySave: '保存', keyGet: 'OpenRouter でキーを取得',
  metaReview: 'メタレビュー',
  draftN: "第 {n} 版",
}
const D: Record<Lang, Dict> = { en, zh, ja }

export const tr = (lang: Lang, k: string, p?: Record<string, string | number>) => {
  const s = (D[lang][k] ?? en[k] ?? k).replace(/\{(\w+)\}/g, (_, n) => String(p?.[n] ?? ''))
  return s
}
export type TFn = (k: string, p?: Record<string, string | number>) => string
export const Ctx = createContext<{ t: TFn; s: Settings; set: (p: Partial<Settings>) => void }>({ t: (k) => k, s: DEFAULTS, set: () => {} })
export const useI = () => useContext(Ctx)
