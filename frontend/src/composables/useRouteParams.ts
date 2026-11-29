/**
 * Composable for extracting and type-safe route parameters
 * @module composables/useRouteParams
 */

import { computed, type ComputedRef } from 'vue'
import { useRoute } from 'vue-router'
import { extractResultId } from '../js/routeUtils'

/**
 * String-only route parameters type
 */
export type StringRouteParams = Record<string, string | undefined>

/**
 * Extracts common route parameters with type safety
 * The resultId filter is carried in the query string
 * @returns Object with computed refs for resultId, accountId, categoryId, and monthId
 */
export function useRouteParams(): {
  resultId: ComputedRef<string | undefined>
  accountId: ComputedRef<string | null>
  categoryId: ComputedRef<string | null>
  monthId: ComputedRef<string | null>
  stringParams: ComputedRef<StringRouteParams>
  convertParamsToString: (params: Record<string, string | string[] | null>) => StringRouteParams
} {
  const route = useRoute()

  const resultId = computed(() => extractResultId(route.query as Record<string, unknown>))

  const accountId = computed(() => {
    const value = route.params.accountId
    return typeof value === 'string' ? value : null
  })

  const categoryId = computed(() => {
    const value = route.params.categoryId
    return typeof value === 'string' ? value : null
  })

  const monthId = computed(() => {
    const value = route.params.monthId
    return typeof value === 'string' ? value : null
  })

  /**
   * Converts RouteParams (which may contain string arrays) to StringRouteParams
   * @param params - Route parameters whose values may be null, strings, or string arrays
   * @returns Parameters with string values only; arrays use their first element,
   *     other values become undefined
   */
  const convertParamsToString = (params: Record<string, string | string[] | null>): StringRouteParams => {
    const stringParams: StringRouteParams = {}
    for (const [key, value] of Object.entries(params)) {
      if (value == null) {
        stringParams[key] = undefined
      } else if (Array.isArray(value)) {
        stringParams[key] = value.length > 0 ? value[0] : undefined
      } else if (typeof value === 'string') {
        stringParams[key] = value
      } else {
        stringParams[key] = undefined
      }
    }
    return stringParams
  }

  /**
   * Gets all route params as StringRouteParams, including the resultId
   * from the query string
   */
  const stringParams = computed<StringRouteParams>(() => ({
    ...convertParamsToString(route.params),
    resultId: resultId.value
  }))

  return {
    resultId,
    accountId,
    categoryId,
    monthId,
    stringParams,
    convertParamsToString
  }
}
