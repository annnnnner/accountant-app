<template>
  <view class="page">
    <view class="content">
      <scroll-view class="calendar-scroll" scroll-x :show-scrollbar="false">
        <view class="calendar-row">
          <view
            v-for="item in dateOptions"
            :key="item.value"
            class="date-chip"
            :class="{ active: item.value === selectedDate }"
            @click="onSelectDate(item.value)"
          >
            <text class="chip-week">{{ item.weekLabel }}</text>
            <text class="chip-date">{{ item.dateLabel }}</text>
            <text v-if="item.isToday" class="chip-tag">今天</text>
          </view>
        </view>
      </scroll-view>

      <view class="board">
        <view class="board-title">今日对账看板</view>
        <view class="board-item">
          <text class="board-label">今日应付下家总计</text>
          <text class="board-value">¥{{ board.totalDownstream }}</text>
        </view>
        <view class="board-item">
          <text class="board-label">今日应收上家总计</text>
          <text class="board-value">¥{{ board.totalUpstream }}</text>
        </view>
        <view class="board-item profit">
          <text class="board-label">今日预估利润</text>
          <text class="board-value">¥{{ board.totalProfit }}</text>
        </view>
      </view>

      <view v-if="isRecording || voiceProcessing" class="voice-status">
        {{ isRecording ? '正在聆听...' : '正在智能记账...' }}
      </view>

      <view class="list-wrap">
        <view class="section-head">
          <view class="section-title">今日流水明细</view>
          <view class="manual-add-btn" @click="goManualAddPage">手动新增</view>
        </view>
        <view v-if="loading" class="status-text">正在加载...</view>
        <view v-else-if="records.length === 0" class="status-text">今天还没有流水记录</view>
        <view
          v-for="item in records"
          :key="item.id"
          class="record-card"
          :class="{ settled: isSettled(item.is_downstream_settled) }"
        >
          <view class="record-top">
            <view class="record-main">
              <text class="record-line">工人：{{ item.worker_name }}</text>
              <text class="record-line">品类：{{ item.task_name }}</text>
              <text class="record-line">数量：{{ item.quantity }}</text>
              <text class="record-line amount">应付：¥{{ item.downstream_amount }}</text>
            </view>
            <view v-if="isSettled(item.is_downstream_settled)" class="settled-tag">已结清</view>
          </view>
          <view class="record-actions">
            <view class="action-btn edit" @click="openQuantityModal(item)">修改数量</view>
            <view class="action-btn danger" @click="onDeleteRecord(item)">删除</view>
            <view
              v-if="!isSettled(item.is_downstream_settled)"
              class="action-btn settle"
              @click="onSettleRecord(item)"
            >
              结清
            </view>
          </view>
        </view>
      </view>
    </view>

    <view class="mic-panel">
      <view
        class="mic-btn"
        :class="{ recording: isRecording, processing: voiceProcessing, pressed: isMicPressed }"
        @touchstart.prevent="onTouchStartMic"
        @touchend.prevent="onTouchEndMic"
        @touchcancel.prevent="onTouchEndMic"
      >
        <text class="mic-icon">🎤</text>
      </view>
      <text class="mic-tip">{{ micTipText }}</text>
    </view>

    <view v-if="showQuantityModal" class="modal-mask">
      <view class="modal-card">
        <text class="modal-title">修改数量</text>
        <view class="modal-field">
          <text class="modal-label">新的数量</text>
          <input v-model.trim="quantityForm.quantityText" class="modal-input" type="number" />
        </view>
        <view class="modal-actions">
          <view class="modal-btn cancel" @click="closeQuantityModal">取消</view>
          <view class="modal-btn confirm" @click="saveQuantityChange">确定保存</view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { onLoad, onShow, onUnload } from '@dcloudio/uni-app'
import { computed, ref } from 'vue'
import { buildApiUrl } from '@/utils/api'

const loading = ref(false)
const isRecording = ref(false)
const voiceProcessing = ref(false)
const isMicPressed = ref(false)
const operating = ref(false)
const records = ref([])
const selectedDate = ref(formatDate(new Date()))
const showQuantityModal = ref(false)
const quantityForm = ref({
  recordId: null,
  quantityText: ''
})
const boardRaw = ref({
  total_downstream_amount: 0,
  total_upstream_amount: 0,
  total_profit: 0
})

const board = computed(() => ({
  totalDownstream: formatMoney(boardRaw.value.total_downstream_amount),
  totalUpstream: formatMoney(boardRaw.value.total_upstream_amount),
  totalProfit: formatMoney(boardRaw.value.total_profit)
}))
const micTipText = computed(() => {
  if (voiceProcessing.value) return '正在处理中...'
  if (isRecording.value || isMicPressed.value) return '正在聆听...'
  return '按住记账或结账'
})

const recorderManager = uni.getRecorderManager()
let hasBindRecorderEvents = false

const dateOptions = computed(() => {
  const base = new Date()
  const list = []
  for (let i = -7; i <= 7; i += 1) {
    const d = new Date(base)
    d.setDate(base.getDate() + i)
    const value = formatDate(d)
    list.push({
      value,
      isToday: value === formatDate(base),
      weekLabel: weekName(d.getDay()),
      dateLabel: `${pad2(d.getMonth() + 1)}/${pad2(d.getDate())}`
    })
  }
  return list
})

onLoad(() => {
  bindRecorderEvents()
  fetchSummary(selectedDate.value)
})

onShow(() => {
  fetchSummary(selectedDate.value)
})

onUnload(() => {
  if (isRecording.value) {
    recorderManager.stop()
  }
})

function onSelectDate(dateStr) {
  selectedDate.value = dateStr
  fetchSummary(dateStr)
}

function fetchSummary(dateStr) {
  loading.value = true
  uni.request({
    url: buildApiUrl('/records/summary'),
    method: 'GET',
    data: { date: dateStr, target_date: dateStr },
    success: (res) => {
      if (res.statusCode !== 200) {
        uni.showToast({ title: '加载失败', icon: 'none' })
        return
      }
      const data = res.data || {}
      boardRaw.value = {
        total_downstream_amount: Number(data.total_downstream_amount || 0),
        total_upstream_amount: Number(data.total_upstream_amount || 0),
        total_profit: Number(data.total_profit || 0)
      }
      records.value = Array.isArray(data.records) ? data.records : []
    },
    fail: () => {
      uni.showToast({ title: '后端连接失败', icon: 'none' })
    },
    complete: () => {
      loading.value = false
    }
  })
}

function bindRecorderEvents() {
  if (hasBindRecorderEvents) return
  hasBindRecorderEvents = true

  recorderManager.onStart(() => {
    isRecording.value = true
  })

  recorderManager.onStop((res) => {
    isRecording.value = false
    isMicPressed.value = false
    const filePath = res?.tempFilePath
    const hasFileSize = typeof res?.fileSize === 'number'
    const fileSize = hasFileSize ? Number(res.fileSize) : -1
    if (!filePath || (hasFileSize && fileSize <= 0)) {
      voiceProcessing.value = false
      uni.showToast({ title: '录音无效，请重试', icon: 'none' })
      return
    }
    uploadVoiceFile(filePath)
  })

  recorderManager.onError(() => {
    isRecording.value = false
    isMicPressed.value = false
    voiceProcessing.value = false
    uni.showToast({ title: '录音失败，可能是浏览器限制', icon: 'none' })
  })
}

function onTouchStartMic() {
  if (voiceProcessing.value) return
  if (isRecording.value) return
  isMicPressed.value = true
  uni.authorize({
    scope: 'scope.record',
    success: () => {
      recorderManager.start({
        format: 'mp3',
        sampleRate: 16000,
        numberOfChannels: 1,
        encodeBitRate: 96000
      })
    },
    fail: () => {
      isMicPressed.value = false
      uni.showToast({ title: '请先允许录音权限', icon: 'none' })
    }
  })
}

function onTouchEndMic() {
  isMicPressed.value = false
  if (!isRecording.value || voiceProcessing.value) return
  voiceProcessing.value = true
  recorderManager.stop()
}

function uploadVoiceFile(filePath) {
  uni.showLoading({ title: '正在智能记账...', mask: true })
  uni.uploadFile({
    url: buildApiUrl('/api/voice-record'),
    filePath,
    name: 'file',
    formData: {
      record_date: selectedDate.value
    },
    success: (res) => {
      const body = safeParseJson(res.data)
      if (res.statusCode !== 200) {
        const detail = body?.detail || '语音处理失败'
        uni.showToast({ title: String(detail), icon: 'none', duration: 2500 })
        return
      }
      uni.showToast({ title: '记账成功', icon: 'success' })
      fetchSummary(selectedDate.value)
    },
    fail: () => {
      uni.showToast({ title: '上传失败，请重试', icon: 'none' })
    },
    complete: () => {
      voiceProcessing.value = false
      uni.hideLoading()
    }
  })
}

function goManualAddPage() {
  uni.navigateTo({
    url: `/pages/add-record/add-record?date=${encodeURIComponent(selectedDate.value)}`
  })
}

function onDeleteRecord(item) {
  uni.showModal({
    title: '确认删除',
    content: '确定要删除这条记录吗？',
    success: (res) => {
      if (!res.confirm) return
      deleteRecordById(item.id)
    }
  })
}

function deleteRecordById(recordId) {
  if (operating.value) return
  operating.value = true
  uni.request({
    url: buildApiUrl(`/records/${recordId}`),
    method: 'DELETE',
    success: (res) => {
      if (res.statusCode !== 200) {
        uni.showToast({ title: String(res.data?.detail || '删除失败'), icon: 'none', duration: 2200 })
        return
      }
      uni.showToast({ title: '删除成功', icon: 'success' })
      fetchSummary(selectedDate.value)
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' }),
    complete: () => {
      operating.value = false
    }
  })
}

function onSettleRecord(item) {
  if (operating.value) return
  operating.value = true
  uni.request({
    url: buildApiUrl(`/records/${item.id}/settle`),
    method: 'PUT',
    success: (res) => {
      if (res.statusCode !== 200) {
        uni.showToast({ title: String(res.data?.detail || '结清失败'), icon: 'none', duration: 2200 })
        return
      }
      uni.showToast({ title: '已结清', icon: 'success' })
      fetchSummary(selectedDate.value)
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' }),
    complete: () => {
      operating.value = false
    }
  })
}

function openQuantityModal(item) {
  quantityForm.value = {
    recordId: item.id,
    quantityText: String(item.quantity)
  }
  showQuantityModal.value = true
}

function closeQuantityModal() {
  showQuantityModal.value = false
}

function saveQuantityChange() {
  const quantity = Number(quantityForm.value.quantityText)
  if (!Number.isInteger(quantity) || quantity <= 0) {
    uni.showToast({ title: '数量必须是正整数', icon: 'none' })
    return
  }
  const recordId = quantityForm.value.recordId
  if (!recordId) {
    uni.showToast({ title: '记录不存在', icon: 'none' })
    return
  }

  showQuantityModal.value = false
  if (operating.value) return
  operating.value = true
  uni.request({
    url: buildApiUrl(`/records/${recordId}`),
    method: 'PUT',
    data: { quantity },
    success: (res) => {
      if (res.statusCode !== 200) {
        uni.showToast({ title: String(res.data?.detail || '修改失败'), icon: 'none', duration: 2200 })
        return
      }
      uni.showToast({ title: '修改成功', icon: 'success' })
      fetchSummary(selectedDate.value)
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' }),
    complete: () => {
      operating.value = false
    }
  })
}

function safeParseJson(raw) {
  if (!raw) return null
  if (typeof raw === 'object') return raw
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function isSettled(flag) {
  return flag === true || flag === 1
}

function formatMoney(n) {
  const value = Number(n || 0)
  return value.toFixed(2)
}

function formatDate(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

function pad2(n) {
  return String(n).padStart(2, '0')
}

function weekName(day) {
  const map = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  return map[day]
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f4f6f9;
  color: #111;
  padding-bottom: 34vh;
  box-sizing: border-box;
}

.content {
  padding: 22rpx;
}

.calendar-scroll {
  white-space: nowrap;
  margin-bottom: 20rpx;
}

.calendar-row {
  display: inline-flex;
  gap: 16rpx;
}

.date-chip {
  width: 154rpx;
  min-height: 130rpx;
  background: #ffffff;
  border-radius: 18rpx;
  padding: 14rpx;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

.date-chip.active {
  background: #0e63ff;
  color: #fff;
}

.chip-week {
  font-size: 30rpx;
  font-weight: 700;
}

.chip-date {
  margin-top: 4rpx;
  font-size: 30rpx;
}

.chip-tag {
  margin-top: 6rpx;
  font-size: 24rpx;
  font-weight: 700;
}

.board {
  background: #fff;
  border-radius: 20rpx;
  padding: 24rpx;
  margin-bottom: 20rpx;
}

.board-title {
  font-size: 42rpx;
  font-weight: 800;
  margin-bottom: 14rpx;
}

.board-item {
  padding: 12rpx 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.board-label {
  font-size: 34rpx;
  font-weight: 600;
}

.board-value {
  font-size: 38rpx;
  font-weight: 800;
}

.board-item.profit .board-value {
  color: #0f9d58;
}

.list-wrap {
  background: #fff;
  border-radius: 20rpx;
  padding: 22rpx;
}

.voice-status {
  background: #fff7e6;
  color: #9a6700;
  font-size: 34rpx;
  font-weight: 700;
  border-radius: 16rpx;
  padding: 18rpx 20rpx;
  margin-bottom: 18rpx;
  text-align: center;
}

.section-title {
  font-size: 40rpx;
  font-weight: 800;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14rpx;
}

.manual-add-btn {
  background: #0e63ff;
  color: #fff;
  font-size: 28rpx;
  font-weight: 700;
  border-radius: 12rpx;
  padding: 10rpx 18rpx;
}

.status-text {
  font-size: 32rpx;
  color: #666;
  padding: 14rpx 0;
}

.record-card {
  margin-top: 12rpx;
  background: #f8f9fb;
  border-radius: 16rpx;
  padding: 18rpx;
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.record-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.record-card.settled {
  background: #eceff3;
  color: #9ca3af;
}

.record-main {
  display: flex;
  flex-direction: column;
  gap: 4rpx;
}

.record-line {
  font-size: 32rpx;
  font-weight: 600;
}

.record-line.amount {
  font-size: 36rpx;
  font-weight: 800;
}

.settled-tag {
  font-size: 28rpx;
  font-weight: 800;
  color: #6b7280;
}

.record-actions {
  display: flex;
  gap: 10rpx;
}

.action-btn {
  flex: 1;
  text-align: center;
  font-size: 28rpx;
  font-weight: 700;
  border-radius: 12rpx;
  padding: 10rpx 6rpx;
}

.action-btn.edit {
  background: #e5e7eb;
  color: #374151;
}

.action-btn.danger {
  background: #ef4444;
  color: #fff;
}

.action-btn.settle {
  background: #0e63ff;
  color: #fff;
}

.mic-panel {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  height: 32vh;
  background: #fff;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  box-shadow: 0 -8rpx 24rpx rgba(0, 0, 0, 0.08);
}

.mic-btn {
  width: 34vw;
  height: 34vw;
  max-width: 260rpx;
  max-height: 260rpx;
  min-width: 210rpx;
  min-height: 210rpx;
  border-radius: 50%;
  background: #0e63ff;
  display: flex;
  align-items: center;
  justify-content: center;
}

.mic-btn.recording {
  background: #ef4444;
}

.mic-btn.processing {
  background: #6b7280;
}

.mic-btn.pressed {
  transform: scale(0.95);
  background: #0a4dc8;
}

.mic-icon {
  font-size: 90rpx;
}

.mic-tip {
  margin-top: 12rpx;
  font-size: 40rpx;
  font-weight: 800;
}

.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: 30rpx;
  box-sizing: border-box;
}

.modal-card {
  width: 100%;
  max-width: 680rpx;
  background: #fff;
  border-radius: 20rpx;
  padding: 26rpx;
  box-sizing: border-box;
}

.modal-title {
  display: block;
  font-size: 44rpx;
  font-weight: 800;
  color: #111;
  margin-bottom: 18rpx;
}

.modal-field {
  margin-bottom: 16rpx;
}

.modal-label {
  display: block;
  font-size: 34rpx;
  font-weight: 700;
  color: #111;
  margin-bottom: 8rpx;
}

.modal-input {
  width: 100%;
  height: 120rpx;
  line-height: 120rpx;
  background: #f5f7fa;
  border-radius: 14rpx;
  padding: 0 22rpx;
  box-sizing: border-box;
  font-size: 38rpx;
  font-weight: 600;
}

.modal-actions {
  display: flex;
  gap: 12rpx;
  margin-top: 10rpx;
}

.modal-btn {
  flex: 1;
  text-align: center;
  border-radius: 12rpx;
  padding: 18rpx 8rpx;
  font-size: 34rpx;
  font-weight: 800;
}

.modal-btn.cancel {
  background: #e5e7eb;
  color: #374151;
}

.modal-btn.confirm {
  background: #0e63ff;
  color: #fff;
}
</style>
