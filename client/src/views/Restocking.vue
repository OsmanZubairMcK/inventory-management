<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <div class="budget-header">
          <label for="budget-slider" class="budget-label">{{ t('restocking.budget') }}</label>
          <span class="budget-value">{{ money(budget) }}</span>
        </div>
        <input
          id="budget-slider"
          v-model.number="budget"
          type="range"
          min="0"
          :max="maxBudget"
          step="500"
          class="budget-slider"
          :style="{ '--fill': sliderFill }"
        />
        <div class="budget-scale">
          <span>{{ money(0) }}</span>
          <span>{{ t('restocking.budgetMax') }}: {{ money(maxBudget) }}</span>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.summary.selectedTotal') }}</div>
          <div class="stat-value">{{ money(selectedTotal) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.summary.remainingBudget') }}</div>
          <div class="stat-value">{{ money(remainingBudget) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.summary.itemCount') }}</div>
          <div class="stat-value">{{ recommendedItems.length }}</div>
        </div>
        <div class="stat-card danger">
          <div class="stat-label">{{ t('restocking.summary.longestLeadTime') }}</div>
          <div class="stat-value">{{ t('restocking.days', { count: longestLeadTime }) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.candidates') }} ({{ candidates.length }})</h3>
        </div>
        <div v-if="candidates.length === 0" class="empty-note">{{ t('restocking.noData') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="num">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
                <th>{{ t('restocking.table.status') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in rankedWithStatus" :key="item.item_sku" :class="{ muted: !item.isRecommended }">
                <td><strong>{{ item.item_sku }}</strong></td>
                <td>{{ translateProductName(item.item_name) }}</td>
                <td>
                  <span :class="['badge', item.trend]">{{ t(`trends.${item.trend}`) }}</span>
                </td>
                <td class="num">{{ item.quantity.toLocaleString() }}</td>
                <td class="num">{{ unitMoney(item.unit_cost) }}</td>
                <td class="num"><strong>{{ money(item.lineTotal) }}</strong></td>
                <td class="num">{{ item.lead_time_days }}</td>
                <td>
                  <span :class="['badge', item.isRecommended ? 'success' : 'warning']">
                    {{ item.isRecommended ? t('restocking.recommended') : t('restocking.overBudget') }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="actions">
        <span v-if="recommendedItems.length === 0" class="hint">{{ t('restocking.noRecommended') }}</span>
        <button
          type="button"
          class="place-order-btn"
          :disabled="recommendedItems.length === 0 || submitting"
          @click="placeOrder"
        >
          {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
        </button>
      </div>

      <div v-if="submitError" class="error submit-error">{{ submitError }}</div>

      <div v-if="confirmation" class="card confirmation">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.successTitle') }}</h3>
        </div>
        <p class="confirmation-message">
          {{ t('restocking.successMessage', { orderNumber: confirmation.order_number }) }}
        </p>
        <dl class="confirmation-grid">
          <div>
            <dt>{{ t('restocking.orderNumber') }}</dt>
            <dd>{{ confirmation.order_number }}</dd>
          </div>
          <div>
            <dt>{{ t('restocking.totalCost') }}</dt>
            <dd>{{ money(confirmation.total_cost) }}</dd>
          </div>
          <div>
            <dt>{{ t('restocking.leadTime') }}</dt>
            <dd>{{ t('restocking.days', { count: confirmation.lead_time_days }) }}</dd>
          </div>
          <div>
            <dt>{{ t('restocking.expectedDelivery') }}</dt>
            <dd>{{ formatDate(confirmation.expected_delivery) }}</dd>
          </div>
        </dl>
        <router-link to="/orders" class="view-orders-link">{{ t('restocking.viewOrders') }}</router-link>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const STEP = 500
const TREND_RANK = { increasing: 0, stable: 1, decreasing: 2 }

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const budget = ref(0) // USD
    const submitting = ref(false)
    const submitError = ref(null)
    const confirmation = ref(null)

    // All monetary values are USD internally; convert only at display time
    const money = (usd) => formatCurrency(usd, currentCurrency.value)
    // Unit costs carry cents (e.g. $6.40); whole-dollar rounding would misstate them
    const unitMoney = (usd) => formatCurrencyWithDecimals(usd, currentCurrency.value, 2)

    const growth = (item) => {
      if (!item.current_demand) return 0
      return (item.forecasted_demand - item.current_demand) / item.current_demand
    }

    // Candidates ranked by trend (increasing, stable, decreasing), then larger growth first
    const candidates = computed(() => {
      return forecasts.value
        .map(item => ({
          ...item,
          quantity: item.forecasted_demand,
          lineTotal: item.forecasted_demand * item.unit_cost
        }))
        .sort((a, b) => {
          const rankDiff = (TREND_RANK[a.trend] ?? 3) - (TREND_RANK[b.trend] ?? 3)
          if (rankDiff !== 0) return rankDiff
          return growth(b) - growth(a)
        })
    })

    const totalAll = computed(() => candidates.value.reduce((sum, i) => sum + i.lineTotal, 0))
    const maxBudget = computed(() => Math.max(STEP, Math.ceil(totalAll.value / STEP) * STEP))

    // Greedy skip-and-continue: walk the ranked list in priority order and take an
    // item if its line total fits in what is left. An item that does not fit is
    // skipped (not a stop condition), so smaller, lower-priority items can still fill the budget.
    const recommended = computed(() => {
      let remaining = budget.value
      const result = []
      for (const item of candidates.value) {
        if (item.lineTotal <= remaining) {
          result.push(item.item_sku)
          remaining -= item.lineTotal
        }
      }
      return new Set(result)
    })

    const rankedWithStatus = computed(() =>
      candidates.value.map(item => ({ ...item, isRecommended: recommended.value.has(item.item_sku) }))
    )
    const recommendedItems = computed(() => rankedWithStatus.value.filter(i => i.isRecommended))
    const selectedTotal = computed(() => recommendedItems.value.reduce((sum, i) => sum + i.lineTotal, 0))
    const remainingBudget = computed(() => budget.value - selectedTotal.value)
    const longestLeadTime = computed(() =>
      recommendedItems.value.reduce((max, i) => Math.max(max, i.lead_time_days), 0)
    )
    const sliderFill = computed(() => `${maxBudget.value ? (budget.value / maxBudget.value) * 100 : 0}%`)

    const formatDate = (dateString) => {
      const date = new Date(dateString)
      if (isNaN(date.getTime())) return dateString
      return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
        budget.value = Math.round((maxBudget.value * 0.5) / STEP) * STEP
      } catch (err) {
        error.value = 'Failed to load forecasts: ' + err.message
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      if (recommendedItems.value.length === 0 || submitting.value) return
      submitting.value = true
      submitError.value = null
      confirmation.value = null
      try {
        confirmation.value = await api.createRestockingOrder({
          budget: budget.value,
          items: recommendedItems.value.map(i => ({ sku: i.item_sku, quantity: i.quantity }))
        })
      } catch (err) {
        submitError.value = err.response?.data?.detail || err.message
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      loading,
      error,
      budget,
      maxBudget,
      candidates,
      rankedWithStatus,
      recommendedItems,
      selectedTotal,
      remainingBudget,
      longestLeadTime,
      sliderFill,
      submitting,
      submitError,
      confirmation,
      money,
      unitMoney,
      formatDate,
      placeOrder,
      translateProductName
    }
  }
}
</script>

<style scoped>
.budget-card {
  padding: 1.25rem 1.5rem;
  margin-bottom: 1.5rem;
}

.budget-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 0.75rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.025em;
}

.budget-value {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 6px;
  border-radius: 999px;
  outline: none;
  cursor: pointer;
  background: linear-gradient(to right, #0f172a 0, #0f172a var(--fill), #e2e8f0 var(--fill), #e2e8f0 100%);
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  border: 2px solid #0f172a;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.25);
}

.budget-slider::-moz-range-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fff;
  border: 2px solid #0f172a;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.25);
}

.budget-slider:focus-visible {
  box-shadow: 0 0 0 3px rgba(15, 23, 42, 0.2);
}

.budget-scale {
  display: flex;
  justify-content: space-between;
  margin-top: 0.5rem;
  font-size: 0.813rem;
  color: #64748b;
}

th.num,
td.num {
  text-align: right;
}

tr.muted td {
  color: #64748b;
}

.empty-note {
  padding: 1.5rem;
  color: #64748b;
}

.actions {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 1rem;
  margin: 1.5rem 0;
}

.hint {
  font-size: 0.875rem;
  color: #64748b;
}

.place-order-btn {
  background: #0f172a;
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 0.625rem 1.5rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.place-order-btn:hover:not(:disabled) {
  background: #1e293b;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.submit-error {
  margin-bottom: 1.5rem;
}

.confirmation {
  padding: 1.25rem 1.5rem;
  border-left: 4px solid #10b981;
}

.confirmation-message {
  color: #64748b;
  margin: 0 0 1rem;
}

.confirmation-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 1rem;
  margin: 0 0 1rem;
}

.confirmation-grid dt {
  font-size: 0.75rem;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.025em;
}

.confirmation-grid dd {
  margin: 0.25rem 0 0;
  font-weight: 600;
  color: #0f172a;
}

.view-orders-link {
  color: #3b82f6;
  font-weight: 500;
  text-decoration: none;
}

.view-orders-link:hover {
  text-decoration: underline;
}
</style>
