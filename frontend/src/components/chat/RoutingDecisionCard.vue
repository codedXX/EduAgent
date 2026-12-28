<template>
  <div class="routing-card">
    <div class="routing-header">
      <el-icon class="routing-icon"><Connection /></el-icon>
      <span class="routing-title">路由决策</span>
      <el-tag :type="status.type" disable-transitions class="status-tag">
        {{ status.text }}
      </el-tag>
    </div>
    <div class="routing-body">
      <div class="routing-agent">
        <span class="label">{{ decision.fallback_used ? '转入服务' : '识别意图' }}</span>
        <span class="mode-text">{{ icons[decision.label] }} {{ decision.agent_display }}</span>
      </div>
      <div class="routing-reason">
        <span class="label">{{ decision.fallback_used ? '降级原因' : '判断依据' }}</span>
        <span class="reason-text">{{ decision.reason }}</span>
      </div>
      <div class="routing-mode">
        <span class="label">执行模式</span>
        <span class="mode-text">{{ status.mode }}</span>
      </div>
      <div class="routing-mode">
        <span class="label">识别方式</span>
        <span class="mode-text">{{ decision.fallback_used ? '系统降级' : '大模型语义识别' }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Connection } from '@element-plus/icons-vue'

type AgentType = 'qa' | 'exam' | 'resume' | 'interview'

export interface RoutingDecision {
  label: AgentType | 'multi_agent' | 'clarify'
  agent_type: AgentType | null
  agent_display: string
  execution_mode: 'single' | 'pipeline' | 'clarify'
  reason: string
  fallback_used: boolean
}

const props = defineProps<{ decision: RoutingDecision }>()

const icons: Record<RoutingDecision['label'], string> = {
  qa: '🤖', exam: '📝', resume: '📄', interview: '🎤',
  multi_agent: '🔗', clarify: '💬',
}

const statuses = {
  single:   { type: 'success', text: '识别成功', mode: '单 Agent 直达' },
  pipeline: { type: 'primary', text: '多 Agent 协同', mode: '分步引导' },
  clarify:  { type: 'warning', text: '需要澄清', mode: '追问确认' },
  fallback: { type: 'warning', text: '已降级处理', mode: '单 Agent 兜底' },
} as const

const status = computed(() =>
  statuses[props.decision.fallback_used ? 'fallback' : props.decision.execution_mode],
)
</script>

<style scoped>
.routing-card {
  background: #f0f7ff;
  border: 1px solid #bae0ff;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 4px;
  font-size: 13px;
}
.routing-header {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
  font-weight: 500;
  color: #1677ff;
}
.routing-icon {
  font-size: 14px;
}
.routing-title {
  flex: 1;
}
.status-tag {
  flex-shrink: 0;
}
.routing-body {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.routing-agent,
.routing-reason,
.routing-mode {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.label {
  color: #57667a;
  min-width: 52px;
  flex-shrink: 0;
}
.reason-text,
.mode-text {
  color: #262626;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
</style>
