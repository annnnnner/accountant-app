<template>
  <view class="page">
    <view class="card">
      <view class="title">新增流水</view>
      <view class="date-line">记账日期：{{ selectedDate }}</view>

      <view class="field">
        <text class="label">选择工人</text>
        <picker
          mode="selector"
          :range="workers"
          range-key="name"
          :value="workerIndex"
          @change="onWorkerChange"
        >
          <view class="picker-box">
            {{ selectedWorker ? selectedWorker.name : '请选择工人' }}
          </view>
        </picker>
      </view>

      <view class="field">
        <text class="label">选择活计</text>
        <picker
          mode="selector"
          :range="taskTypes"
          range-key="name"
          :value="taskIndex"
          @change="onTaskChange"
        >
          <view class="picker-box">
            {{ selectedTask ? selectedTask.name : '请选择活计' }}
          </view>
        </picker>
      </view>

      <view class="price-box">
        <view class="price-line">
          <text class="price-label">上家单价：</text>
          <text class="price-value">¥{{ selectedTask ? formatMoney(selectedTask.upstream_price) : '--' }}</text>
        </view>
        <view class="price-line">
          <text class="price-label">下家单价：</text>
          <text class="price-value">¥{{ selectedTask ? formatMoney(selectedTask.downstream_price) : '--' }}</text>
        </view>
      </view>

      <view class="field">
        <text class="label">数量</text>
        <input v-model.trim="quantityText" class="input-box" type="number" placeholder="请输入数量" />
      </view>

      <view class="actions">
        <view class="btn cancel" @click="goBack">取消</view>
        <view class="btn confirm" @click="saveRecord">保存</view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { buildApiUrl } from '@/utils/api'

const workers = ref([])
const taskTypes = ref([])
const workerIndex = ref(-1)
const taskIndex = ref(-1)
const selectedDate = ref(formatDate(new Date()))
const quantityText = ref('')
const saving = ref(false)

const selectedWorker = computed(() => workers.value[workerIndex.value] || null)
const selectedTask = computed(() => taskTypes.value[taskIndex.value] || null)

onLoad((query) => {
  if (query?.date) {
    selectedDate.value = query.date
  }
  loadOptions()
})

function loadOptions() {
  uni.request({
    url: buildApiUrl('/workers'),
    method: 'GET',
    success: (res) => {
      workers.value = Array.isArray(res.data) ? res.data : []
    }
  })

  uni.request({
    url: buildApiUrl('/task-types'),
    method: 'GET',
    success: (res) => {
      taskTypes.value = Array.isArray(res.data) ? res.data : []
    }
  })
}

function onWorkerChange(e) {
  workerIndex.value = Number(e.detail.value)
}

function onTaskChange(e) {
  taskIndex.value = Number(e.detail.value)
}

function saveRecord() {
  if (saving.value) return
  if (!selectedWorker.value) {
    uni.showToast({ title: '请先选择工人', icon: 'none' })
    return
  }
  if (!selectedTask.value) {
    uni.showToast({ title: '请先选择活计', icon: 'none' })
    return
  }

  const quantity = Number(quantityText.value)
  if (!Number.isInteger(quantity) || quantity <= 0) {
    uni.showToast({ title: '数量必须是正整数', icon: 'none' })
    return
  }

  const upstreamPrice = Number(selectedTask.value.upstream_price || 0)
  const downstreamPrice = Number(selectedTask.value.downstream_price || 0)
  const upstreamAmount = round2(upstreamPrice * quantity)
  const downstreamAmount = round2(downstreamPrice * quantity)
  const profit = round2(upstreamAmount - downstreamAmount)

  saving.value = true
  uni.showLoading({ title: '正在保存...' })
  uni.request({
    url: buildApiUrl('/records'),
    method: 'POST',
    data: {
      worker_id: selectedWorker.value.id,
      task_type_id: selectedTask.value.id,
      quantity,
      record_date: selectedDate.value,
      upstream_price: upstreamPrice,
      downstream_price: downstreamPrice,
      upstream_amount: upstreamAmount,
      downstream_amount: downstreamAmount,
      profit
    },
    success: (res) => {
      if (res.statusCode !== 200) {
        uni.showToast({ title: String(res.data?.detail || '保存失败'), icon: 'none', duration: 2200 })
        return
      }
      uni.showToast({ title: '新增成功', icon: 'success' })
      setTimeout(() => {
        uni.navigateBack()
      }, 250)
    },
    fail: () => {
      uni.showToast({ title: '请求失败', icon: 'none' })
    },
    complete: () => {
      saving.value = false
      uni.hideLoading()
    }
  })
}

function goBack() {
  uni.navigateBack()
}

function round2(n) {
  return Math.round((Number(n) + Number.EPSILON) * 100) / 100
}

function formatMoney(n) {
  return Number(n || 0).toFixed(2)
}

function formatDate(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

function pad2(n) {
  return String(n).padStart(2, '0')
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f4f6f9;
  padding: 24rpx;
  box-sizing: border-box;
}

.card {
  background: #fff;
  border-radius: 20rpx;
  padding: 24rpx;
}

.title {
  font-size: 48rpx;
  font-weight: 800;
  color: #111;
}

.date-line {
  margin-top: 8rpx;
  font-size: 30rpx;
  color: #4b5563;
}

.field {
  margin-top: 20rpx;
}

.label {
  display: block;
  font-size: 34rpx;
  font-weight: 700;
  margin-bottom: 10rpx;
  color: #111;
}

.picker-box {
  min-height: 108rpx;
  background: #f5f7fa;
  border-radius: 14rpx;
  padding: 24rpx 20rpx;
  box-sizing: border-box;
  font-size: 36rpx;
  font-weight: 600;
  color: #111;
}

.input-box {
  width: 100%;
  height: 108rpx;
  line-height: 108rpx;
  background: #f5f7fa;
  border-radius: 14rpx;
  padding: 0 20rpx;
  box-sizing: border-box;
  font-size: 36rpx;
  font-weight: 600;
  color: #111;
}

.price-box {
  margin-top: 18rpx;
  background: #eff6ff;
  border-radius: 14rpx;
  padding: 16rpx 18rpx;
}

.price-line {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6rpx 0;
}

.price-label {
  font-size: 32rpx;
  font-weight: 600;
  color: #1f2937;
}

.price-value {
  font-size: 34rpx;
  font-weight: 800;
  color: #0e63ff;
}

.actions {
  display: flex;
  gap: 12rpx;
  margin-top: 24rpx;
}

.btn {
  flex: 1;
  text-align: center;
  font-size: 36rpx;
  font-weight: 800;
  border-radius: 12rpx;
  padding: 18rpx 8rpx;
}

.btn.cancel {
  background: #e5e7eb;
  color: #374151;
}

.btn.confirm {
  background: #0e63ff;
  color: #fff;
}
</style>
