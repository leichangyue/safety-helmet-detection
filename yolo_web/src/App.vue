<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'

const tabs = ['实时监控', '文件检测', '告警记录']
const tab = ref(tabs[0])
const info = ref(null)
const sessions = ref([])
const alerts = ref([])
const statusFilter = ref('')
const offset = ref(0)
const connected = ref(null)
const error = ref('')
const working = ref(false)
const camera = ref(0)
const point = ref('')
const sourceType = ref('camera')
const network = ref('')
const selection = ref([])
const video = ref(null)
const results = ref([])
const batch = ref({ done: 0, total: 0, running: false })
const activeStates = ['starting', 'running', 'reconnecting']
const sessionLabels = { starting: '正在启动', running: '检测中', reconnecting: '正在重连', completed: '已完成', stopped: '已停止', failed: '失败' }
const alertLabels = { pending: '待处理', confirmed: '已确认', dismissed: '误报' }
const imageTypes = /\.(jpe?g|png|bmp|webp)$/i
const running = computed(() => sessions.value.filter(session => activeStates.includes(session.state)).length)
let timer
let alive = true
let refreshVersion = 0
let cancelBatch = false

async function api(path, options) {
  const response = await fetch('/api/' + path, options)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    const message = typeof payload?.detail === 'string' ? payload.detail : '请求失败（' + response.status + '）'
    throw new Error(message)
  }
  return response.json()
}

function json(method, payload) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }
}

function upload(file) {
  const body = new FormData()
  body.append('file', file)
  return { method: 'POST', body }
}

async function refresh() {
  const version = ++refreshVersion
  const query = new URLSearchParams({ offset: String(offset.value) })
  if (statusFilter.value) query.set('status', statusFilter.value)
  try {
    const snapshot = await Promise.all([api('info'), api('sessions'), api('alerts?' + query)])
    if (version !== refreshVersion || !alive) return
    const [modelInfo, activeSessions, recentAlerts] = snapshot
    info.value = modelInfo
    sessions.value = activeSessions
    alerts.value = recentAlerts
    connected.value = true
  } catch {
    if (version === refreshVersion && alive) connected.value = false
  }
}

async function poll() {
  await refresh()
  if (alive) timer = setTimeout(poll, 900)
}

onMounted(poll)
onUnmounted(() => { alive = false; cancelBatch = true; clearTimeout(timer) })

async function action(request, destination) {
  if (working.value) return
  working.value = true
  error.value = ''
  try {
    await request()
    if (destination) tab.value = destination
    await refresh()
  } catch (reason) {
    error.value = reason.message
    await refresh()
  } finally {
    working.value = false
  }
}

function startPoint() {
  const name = point.value.trim() || (sourceType.value === 'camera' ? '摄像头 ' + camera.value : network.value)
  action(() => api('sessions', json('POST', { kind: sourceType.value, name, camera: camera.value, key: network.value })))
}

function startVideo() {
  if (!video.value) return
  action(() => api('videos', upload(video.value)), tabs[0])
}

function selectImages(event) {
  const allFiles = Array.from(event.target.files)
  selection.value = allFiles.filter(file => imageTypes.test(file.name))
  error.value = !selection.value.length && allFiles.length ? '所选内容没有支持的图片。' : ''
}

async function inspectImages() {
  if (!selection.value.length || batch.value.running) return
  error.value = ''
  const files = selection.value.slice()
  results.value = []
  batch.value = { done: 0, total: files.length, running: true }
  cancelBatch = false
  for (const [index, file] of files.entries()) {
    if (cancelBatch) break
    const name = file.webkitRelativePath || file.name
    try {
      results.value.push({ index, name, ...await api('images', upload(file)) })
    } catch (reason) {
      results.value.push({ index, name, error: reason.message })
    }
    batch.value.done++
  }
  batch.value.running = false
}

function changePage(newOffset) {
  offset.value = newOffset
  refresh()
}

function timestamp(value) {
  return value ? new Date(value * 1000).toLocaleString('zh-CN', { hour12: false }) : '—'
}
</script>

<template>
  <a class="skip-link" href="#main">跳到主内容</a>
  <header class="masthead">
    <div class="brand">
      <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M5 19h22M8 19v-2a8 8 0 0 1 16 0v2M16 9v6M5 19v3h22v-3" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg></span>
      <span>工地安全帽监控</span>
    </div>
    <nav aria-label="主导航">
      <button v-for="name in tabs" :key="name" :aria-current="tab === name ? 'page' : undefined" @click="tab = name">{{ name }}</button>
    </nav>
    <div class="connection" :class="{ online: connected }" role="status"><span></span>{{ connected === null ? '连接中' : connected ? '服务在线' : '服务连接失败' }}</div>
  </header>
  <main id="main">
    <div class="page-heading"><h1>{{ tab }}</h1><p v-if="info">模型 <span class="technical">{{ info.model }}</span></p></div>
    <p v-if="info && !info.weights_present" class="notice">找不到模型权重，请在服务端配置 YOLO_MONITOR_MODEL。</p>
    <p v-if="error" class="notice failure" role="alert">{{ error }}</p>
    <template v-if="tab === tabs[0]">
      <form class="source-bar" @submit.prevent="startPoint">
        <label>视频源<select v-model="sourceType"><option value="camera">主机摄像头</option><option v-if="info?.network_sources.length" value="network">网络摄像头</option></select></label>
        <label v-if="sourceType === 'camera'">设备编号<input v-model.number="camera" type="number" min="0" max="9" required></label>
        <label v-else>配置点位<select v-model="network" required><option disabled value="">请选择</option><option v-for="key in info?.network_sources" :key="key">{{ key }}</option></select></label>
        <label>点位名称<input v-model="point" maxlength="80" placeholder="例如 东门入口"></label>
        <button class="primary" :disabled="working || !connected">启动检测</button>
      </form>
      <div class="section-heading"><h2>检测点位</h2><span>{{ running }} / 4 路活跃</span></div>
      <div v-if="!sessions.length" class="empty">
        <span aria-hidden="true" class="viewfinder">◎</span>
        <strong>当前没有检测会话</strong>
        <p>启动主机摄像头，或上传视频作为一个检测点位。</p>
        <button @click="tab = tabs[1]">前往文件检测</button>
      </div>
      <div v-else class="session-grid">
        <article v-for="item in sessions" :key="item.id" class="session">
          <header><h3>{{ item.name }}</h3><span class="indicator" :data-state="item.state">{{ sessionLabels[item.state] }}</span></header>
          <div class="preview">
            <img v-if="item.last_frame" :src="'/api/sessions/' + item.id + '/frame?t=' + item.last_frame" :alt="item.name + ' 检测画面'">
            <span v-else>{{ item.error || '等待首帧' }}</span>
          </div>
          <footer>
            <div><strong>{{ item.frames }} 帧</strong><small>最近画面 {{ timestamp(item.last_frame) }}</small></div>
            <button v-if="activeStates.includes(item.state)" :disabled="working" @click="action(() => api('sessions/' + item.id + '/stop', { method: 'POST' }))">停止检测</button>
          </footer>
          <p v-if="item.error && item.last_frame" class="session-error">{{ item.error }}</p>
        </article>
      </div>
    </template>
    <template v-else-if="tab === tabs[1]">
      <div class="upload-grid">
        <section>
          <h2>图片与文件夹</h2>
          <p>支持 JPG、PNG、BMP、WebP，单张不超过 16 MiB。</p>
          <label class="file-choice">选择图片<input type="file" multiple accept=".jpg,.jpeg,.png,.bmp,.webp" :disabled="batch.running" @change="selectImages"></label>
          <label class="file-choice">选择文件夹<input type="file" webkitdirectory multiple :disabled="batch.running" @change="selectImages"></label>
          <button class="primary" :disabled="!connected || !selection.length || batch.running" @click="inspectImages">检测 {{ selection.length }} 张图片</button>
          <button v-if="batch.running" @click="cancelBatch = true">停止批量检测</button>
          <div v-if="batch.total" class="progress">
            <progress :value="batch.done" :max="batch.total" aria-label="图片检测进度"></progress>
            <span role="status">{{ batch.running ? '处理中' : batch.done < batch.total ? '已停止' : '处理完成' }} {{ batch.done }} / {{ batch.total }}</span>
          </div>
        </section>
        <section>
          <h2>视频文件</h2>
          <p>支持 MP4、AVI、MOV、MKV、WebM，不超过 256 MiB。上传后可在实时监控查看结果。</p>
          <label class="file-choice">选择视频<input type="file" accept=".mp4,.avi,.mov,.mkv,.webm" @change="video = $event.target.files[0] || null"></label>
          <button class="primary" :disabled="!connected || !video || working" @click="startVideo">{{ working ? '正在上传' : '上传并检测' }}</button>
        </section>
      </div>
      <div v-if="results.length" class="section-heading"><h2>检测结果</h2><span>{{ results.length }} 张</span></div>
      <div class="results-grid">
        <article v-for="item in results" :key="item.index" class="result">
          <img v-if="item.jpeg" loading="lazy" :src="'data:image/jpeg;base64,' + item.jpeg" :alt="item.name + ' 检测结果'">
          <h3>{{ item.name }}</h3>
          <p>{{ item.error || (item.violation ? '发现疑似未戴安全帽' : '未检出未戴安全帽') }}</p>
        </article>
      </div>
    </template>
    <template v-else>
      <div class="section-heading"><h2>历史告警</h2><label>处置状态 <select v-model="statusFilter" @change="changePage(0)"><option value="">全部</option><option value="pending">待处理</option><option value="confirmed">已确认</option><option value="dismissed">误报</option></select></label></div>
      <div v-if="!alerts.length" class="empty compact"><strong>没有符合条件的告警</strong></div>
      <div v-else class="alert-list">
        <article v-for="item in alerts" :key="item.id" class="alert">
          <a :href="'/api/alerts/' + item.id + '/image'" target="_blank" rel="noopener"><img loading="lazy" :src="'/api/alerts/' + item.id + '/image'" :alt="item.point + ' 告警截图，点击查看原图'"></a>
          <div><h3>{{ item.point }}</h3><p>{{ timestamp(item.created) }} · {{ alertLabels[item.status] }}</p><small v-if="item.reviewed">处理于 {{ timestamp(item.reviewed) }}</small></div>
          <div v-if="item.status === 'pending'" class="alert-actions">
            <button class="primary" :disabled="working" @click="action(() => api('alerts/' + item.id, json('PATCH', { status: 'confirmed' })))">确认告警</button>
            <button :disabled="working" @click="action(() => api('alerts/' + item.id, json('PATCH', { status: 'dismissed' })))">标为误报</button>
          </div>
        </article>
      </div>
      <div v-if="offset || alerts.length === 100" class="pagination">
        <button :disabled="!offset" @click="changePage(offset - 100)">上一页</button>
        <button :disabled="alerts.length < 100" @click="changePage(offset + 100)">下一页</button>
      </div>
    </template>
  </main>
</template>
