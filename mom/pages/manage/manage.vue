<template>
  <view class="page">
    <view class="container">
      <view class="section">
        <view class="section-head">
          <text class="section-title">活计单价管理</text>
          <view class="add-btn" @click="onAddTaskType">新增</view>
        </view>

        <view v-if="loadingTaskTypes" class="status-text">正在加载品类...</view>
        <view v-else-if="taskTypes.length === 0" class="status-text">暂无活计品类</view>
        <view v-for="item in taskTypes" :key="item.id" class="card">
          <view class="card-head">
            <text class="line">名称：{{ item.name }}</text>
            <view class="delete-btn" @click="onDeleteTaskType(item)">删除</view>
          </view>
          <text class="line">进价：¥{{ toMoney(item.upstream_price) }}</text>
          <text class="line">出价：¥{{ toMoney(item.downstream_price) }}</text>
          <text class="line profit">单件利润：¥{{ toMoney(item.upstream_price - item.downstream_price) }}</text>
        </view>
      </view>

      <view class="section">
        <view class="section-head">
          <text class="section-title">工人名册管理</text>
          <view class="add-btn" @click="onAddWorker">新增</view>
        </view>

        <view v-if="loadingWorkers" class="status-text">正在加载工人...</view>
        <view v-else-if="workers.length === 0" class="status-text">暂无工人</view>
        <view v-for="item in workers" :key="item.id" class="card">
          <view class="card-head">
            <text class="line">称呼：{{ item.name }}</text>
            <view class="delete-btn" @click="onDeleteWorker(item)">删除</view>
          </view>
        </view>
      </view>
    </view>

    <view v-if="showTaskTypeModal" class="modal-mask">
      <view class="modal-card">
        <text class="modal-title">新增活计</text>

        <view class="modal-field">
          <text class="modal-label">活计名称</text>
          <input
            v-model.trim="taskTypeForm.name"
            class="modal-input"
            placeholder="例如：红丝带"
            maxlength="30"
          />
        </view>

        <view class="modal-field">
          <text class="modal-label">上家单价</text>
          <input
            v-model.trim="taskTypeForm.upstreamPrice"
            class="modal-input"
            placeholder="例如：0.5"
            type="digit"
          />
        </view>

        <view class="modal-field">
          <text class="modal-label">下家单价</text>
          <input
            v-model.trim="taskTypeForm.downstreamPrice"
            class="modal-input"
            placeholder="例如：0.4"
            type="digit"
          />
        </view>

        <view class="modal-actions">
          <view class="modal-btn cancel" @click="closeTaskTypeModal">取消</view>
          <view class="modal-btn confirm" @click="saveTaskTypeFromModal">确定保存</view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { onLoad } from '@dcloudio/uni-app'
import { ref } from 'vue'
import { buildApiUrl } from '@/utils/api'

const taskTypes = ref([])
const workers = ref([])
const loadingTaskTypes = ref(false)
const loadingWorkers = ref(false)
const showTaskTypeModal = ref(false)
const taskTypeForm = ref({
  name: '',
  upstreamPrice: '',
  downstreamPrice: ''
})

onLoad(() => {
  refreshAll()
})

function refreshAll() {
  fetchTaskTypes()
  fetchWorkers()
}

function fetchTaskTypes() {
  loadingTaskTypes.value = true
  uni.request({
    url: buildApiUrl('/task-types'),
    method: 'GET',
    success: (res) => {
      if (res.statusCode === 200) {
        taskTypes.value = Array.isArray(res.data) ? res.data : []
      } else {
        uni.showToast({ title: '品类加载失败', icon: 'none' })
      }
    },
    fail: () => uni.showToast({ title: '后端连接失败', icon: 'none' }),
    complete: () => {
      loadingTaskTypes.value = false
    }
  })
}

function fetchWorkers() {
  loadingWorkers.value = true
  uni.request({
    url: buildApiUrl('/workers'),
    method: 'GET',
    success: (res) => {
      if (res.statusCode === 200) {
        workers.value = Array.isArray(res.data) ? res.data : []
      } else {
        uni.showToast({ title: '工人加载失败', icon: 'none' })
      }
    },
    fail: () => uni.showToast({ title: '后端连接失败', icon: 'none' }),
    complete: () => {
      loadingWorkers.value = false
    }
  })
}

function onAddTaskType() {
  taskTypeForm.value = { name: '', upstreamPrice: '', downstreamPrice: '' }
  showTaskTypeModal.value = true
}

function closeTaskTypeModal() {
  showTaskTypeModal.value = false
}

function saveTaskTypeFromModal() {
  const name = taskTypeForm.value.name
  const upstreamPrice = Number(taskTypeForm.value.upstreamPrice)
  const downstreamPrice = Number(taskTypeForm.value.downstreamPrice)
  if (!name) {
    uni.showToast({ title: '请输入活计名称', icon: 'none' })
    return
  }
  if (Number.isNaN(upstreamPrice) || Number.isNaN(downstreamPrice)) {
    uni.showToast({ title: '单价必须是数字', icon: 'none' })
    return
  }
  createTaskType(name, upstreamPrice, downstreamPrice)
  showTaskTypeModal.value = false
}

function onAddWorker() {
  promptText('新增工人', '请输入工人称呼（如：11号楼）', (name) => createWorker(name))
}

function promptText(title, placeholder, onConfirm) {
  uni.showModal({
    title,
    editable: true,
    placeholderText: placeholder,
    success: (res) => {
      if (!res.confirm) return
      const text = (res.content || '').trim()
      if (!text) {
        uni.showToast({ title: '内容不能为空', icon: 'none' })
        return
      }
      onConfirm(text)
    }
  })
}

function createTaskType(name, upstreamPrice, downstreamPrice) {
  uni.request({
    url: buildApiUrl('/task-types'),
    method: 'POST',
    data: {
      name,
      upstream_price: upstreamPrice,
      downstream_price: downstreamPrice
    },
    success: (res) => {
      if (res.statusCode === 200) {
        uni.showToast({ title: '新增成功', icon: 'success' })
        fetchTaskTypes()
      } else {
        uni.showToast({ title: String(res.data?.detail || '新增失败'), icon: 'none', duration: 2200 })
      }
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' })
  })
}

function onDeleteTaskType(item) {
  uni.showModal({
    title: '确认删除',
    content: `确定删除活计“${item.name}”吗？`,
    success: (res) => {
      if (!res.confirm) return
      deleteTaskType(item.id)
    }
  })
}

function deleteTaskType(taskTypeId) {
  uni.request({
    url: buildApiUrl(`/task-types/${taskTypeId}`),
    method: 'DELETE',
    success: (res) => {
      if (res.statusCode === 200) {
        uni.showToast({ title: '删除成功', icon: 'success' })
        fetchTaskTypes()
      } else {
        uni.showToast({ title: String(res.data?.detail || '删除失败'), icon: 'none', duration: 2200 })
      }
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' })
  })
}

function createWorker(name) {
  uni.request({
    url: buildApiUrl('/workers'),
    method: 'POST',
    data: { name },
    success: (res) => {
      if (res.statusCode === 200) {
        uni.showToast({ title: '新增成功', icon: 'success' })
        fetchWorkers()
      } else {
        uni.showToast({ title: String(res.data?.detail || '新增失败'), icon: 'none', duration: 2200 })
      }
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' })
  })
}

function onDeleteWorker(item) {
  uni.showModal({
    title: '确认删除',
    content: `确定删除工人“${item.name}”吗？`,
    success: (res) => {
      if (!res.confirm) return
      deleteWorker(item.id)
    }
  })
}

function deleteWorker(workerId) {
  uni.request({
    url: buildApiUrl(`/workers/${workerId}`),
    method: 'DELETE',
    success: (res) => {
      if (res.statusCode === 200) {
        uni.showToast({ title: '删除成功', icon: 'success' })
        fetchWorkers()
      } else {
        uni.showToast({ title: String(res.data?.detail || '删除失败'), icon: 'none', duration: 2200 })
      }
    },
    fail: () => uni.showToast({ title: '请求失败', icon: 'none' })
  })
}

function toMoney(n) {
  return Number(n || 0).toFixed(2)
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f4f6f9;
  padding: 20rpx;
  box-sizing: border-box;
}

.container {
  display: flex;
  flex-direction: column;
  gap: 20rpx;
}

.section {
  background: #ffffff;
  border-radius: 20rpx;
  padding: 20rpx;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16rpx;
}

.section-title {
  font-size: 42rpx;
  font-weight: 800;
  color: #111;
}

.add-btn {
  background: #0e63ff;
  color: #fff;
  font-size: 36rpx;
  font-weight: 800;
  padding: 16rpx 30rpx;
  border-radius: 14rpx;
}

.status-text {
  font-size: 32rpx;
  color: #666;
  padding: 8rpx 0;
}

.card {
  background: #f8f9fb;
  border-radius: 16rpx;
  padding: 18rpx;
  margin-bottom: 12rpx;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.line {
  display: block;
  font-size: 34rpx;
  font-weight: 600;
  color: #111;
  margin: 2rpx 0;
}

.line.profit {
  color: #0f9d58;
  font-weight: 800;
}

.delete-btn {
  background: #ef4444;
  color: #fff;
  font-size: 30rpx;
  font-weight: 800;
  border-radius: 12rpx;
  padding: 10rpx 20rpx;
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
  background: #f5f7fa;
  border-radius: 14rpx;
  height: 120rpx;
  line-height: 120rpx;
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
