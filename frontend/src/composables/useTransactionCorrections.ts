/**
 * Composable for transaction corrections (category, merchant, notice)
 * shared by the transaction table pages
 * @module composables/useTransactionCorrections
 */

import { computed, type ComputedRef } from 'vue'
import { useGettext } from 'vue3-gettext'
import { useFeedbackStore } from '../stores/feedback'
import { useDatasetStore } from '../stores/dataset'
import { updateTransaction, undoTransaction } from '../js/api'
import type { Column } from '../types/column'
import EditableCell from '../components/data/EditableCell.vue'
import UndoCorrectionCell from '../components/data/UndoCorrectionCell.vue'
import type {
  TransactionListItem,
  TransactionUpdatePayload
} from '../types/api'

/** Maximum length of the partner (merchant) field, matches the backend */
const PARTNER_MAX_LENGTH = 255

/** Maximum length of the notice field, matches the backend */
const NOTICE_MAX_LENGTH = 500

/** Category id marker used by the frontend for uncategorized transactions */
export const UNCATEGORIZED = 'uncategorized'

// Correctable column keys whose cells are highlighted when corrected
const CORRECTED_COLUMNS = ['category_id', 'merchant', 'notice'] as const

// A field is corrected when its applied value differs from its original;
// rows created by the current API always carry the original values
/**
 * Checks whether the category of a transaction is corrected
 * @param txn - Transaction to check
 * @returns True if the applied category differs from the original
 */
export function isCategoryCorrected(txn: TransactionListItem): boolean {
  return txn.category_id !== txn.original_category_id
}

/**
 * Checks whether the merchant of a transaction is corrected
 * @param txn - Transaction to check
 * @returns True if a partner is set and differs from the original
 */
export function isMerchantCorrected(txn: TransactionListItem): boolean {
  return txn.partner !== null && txn.partner !== txn.original_partner
}

/**
 * Checks whether the notice of a transaction is corrected
 * @param txn - Transaction to check
 * @returns True if the applied notice differs from the original
 */
export function isNoticeCorrected(txn: TransactionListItem): boolean {
  return txn.notice !== txn.original_notice
}

/**
 * Checks whether any correctable field of a transaction is corrected
 * @param txn - Transaction to check
 * @returns True if the category, merchant, or notice is corrected
 */
export function isCorrected(txn: TransactionListItem): boolean {
  return (
    isCategoryCorrected(txn) ||
    isMerchantCorrected(txn) ||
    isNoticeCorrected(txn)
  )
}

/**
 * Applied merchant value shown in the table, falling back to the
 * original partner when no correction exists
 * @param txn - Transaction whose merchant value to return
 * @returns Applied partner, falling back to the original partner, else ''
 */
export function merchantOf(txn: TransactionListItem): string {
  return txn.partner ?? txn.original_partner ?? ''
}

/**
 * Per-cell row ids used by the cell highlight lookup of the data table
 * @param txn - Transaction to build the row ids for
 * @returns Row ids keyed by corrected column key
 */
export function correctedRowIds(
  txn: TransactionListItem
): Record<string, string> {
  return {
    category_id: `${txn.id}|category_id`,
    merchant: `${txn.id}|merchant`,
    notice: `${txn.id}|notice`
  }
}

/**
 * Factory for the correctable table columns shared by the transaction
 * table pages: category (dropdown), merchant, notice, and the
 * edit-mode undo column.
 * @param gettext - Translation function of the page
 * @param saveCorrection - Persists a correction (from
 *  useTransactionCorrections)
 * @param undoCorrection - Undoes all corrections (from
 *  useTransactionCorrections)
 * @returns Column factories keyed by field
 */
export function editableCorrectionColumns(
  gettext: (msgid: string) => string,
  saveCorrection: (transactionId: number, payload: TransactionUpdatePayload) => Promise<void>,
  undoCorrection: (transactionId: number) => Promise<void>
): {
  categoryColumn: (filterOptions: Array<{ value: string; label: string }>) => Column
  merchantColumn: () => Column
  noticeColumn: () => Column
  undoColumn: () => Column
} {
  const transactionIdOf = (row?: Record<string, unknown>): number =>
    Number(row?.transaction_id)

  const categoryColumn = (
    filterOptions: Array<{ value: string; label: string }>
  ): Column => ({
    key: 'category_id',
    title: gettext('Category'),
    component: EditableCell,
    filterOptions,
    componentProps: (_value: unknown, row?: Record<string, unknown>) => ({
      editor: 'select' as const,
      value: String(row?.category_id ?? UNCATEGORIZED),
      applyToFuture: true,
      save: (categoryId: string | null, applyToFuture?: boolean) =>
        saveCorrection(transactionIdOf(row), {
          category_id: categoryId,
          apply_to_future: applyToFuture
        })
    })
  })

  const merchantColumn = (): Column => ({
    key: 'merchant',
    title: gettext('Merchant'),
    component: EditableCell,
    componentProps: (value: unknown, row?: Record<string, unknown>) => ({
      editor: 'text' as const,
      value: String(value ?? ''),
      maxLength: PARTNER_MAX_LENGTH,
      allowEmpty: false,
      applyToFuture: true,
      save: (partner: string, applyToFuture?: boolean) =>
        saveCorrection(transactionIdOf(row), {
          partner,
          apply_to_future: applyToFuture
        })
    })
  })

  const noticeColumn = (): Column => ({
    key: 'notice',
    title: gettext('Notice'),
    component: EditableCell,
    componentProps: (value: unknown, row?: Record<string, unknown>) => ({
      editor: 'text' as const,
      value: String(value ?? ''),
      maxLength: NOTICE_MAX_LENGTH,
      allowEmpty: true,
      save: (notice: string) =>
        saveCorrection(transactionIdOf(row), { notice })
    })
  })

  const undoColumn = (): Column => ({
    key: 'undo',
    title: gettext('Edit'),
    sortable: false,
    filterable: false,
    searchable: false,
    component: UndoCorrectionCell,
    componentProps: (_value: unknown, row?: Record<string, unknown>) => ({
      corrected: row?.corrected === true,
      undo: () => undoCorrection(transactionIdOf(row))
    })
  })

  return { categoryColumn, merchantColumn, noticeColumn, undoColumn }
}

/**
 * Result of the useTransactionCorrections composable
 */
export interface TransactionCorrections {
  /** Persists a correction and refreshes the local row */
  saveCorrection: (
    transactionId: number,
    payload: TransactionUpdatePayload
  ) => Promise<void>
  /** Undoes all corrections of a transaction and refreshes the local row */
  undoCorrection: (transactionId: number) => Promise<void>
  /** Cell highlight map keyed by row id for the data table */
  correctedCellHighlights: ComputedRef<Record<string, string[]>>
}

/**
 * Creates correction persistence and corrected-state helpers for a
 * transaction table.
 *
 * The caller passes a getter to the mutable transaction list so saved
 * and undone transactions replace their row in place. Errors from the
 * API are rethrown so the editing cell can display them inline;
 * successful operations are confirmed through the feedback store.
 * @param transactions - Getter returning the current transaction list
 * @returns Correction persistence functions and the highlight map
 */
export function useTransactionCorrections(
  transactions: () => TransactionListItem[]
): TransactionCorrections {
  const { $gettext } = useGettext()
  const feedbackStore = useFeedbackStore()
  const datasetStore = useDatasetStore()

  // Replace the row of the same id so the table refreshes in place
  const replaceTransaction = (transaction: TransactionListItem): void => {
    const list = transactions()
    const index = list.findIndex(t => t.id === transaction.id)
    if (index !== -1) {
      list.splice(index, 1, transaction)
    }
  }

  // Persist a correction, refresh the local row, and confirm the outcome.
  // Errors are rethrown so the editing cell can display them inline.
  const saveCorrection = async (
    transactionId: number,
    payload: TransactionUpdatePayload
  ): Promise<void> => {
    const transaction = await updateTransaction(transactionId, payload)
    replaceTransaction(transaction)
    if (payload.apply_to_future) {
      // The backend also re-categorized the merchant's other
      // transactions; cached datasets cannot be patched in place
      datasetStore.invalidateAll()
    } else {
      // Keep other cached datasets (other pages) in sync without a refetch
      datasetStore.replaceTransaction(transaction)
    }
    feedbackStore.showSuccess($gettext('Transaction updated'))
  }

  // Undo all corrections of a transaction and refresh the local row.
  // Errors are rethrown so the undo cell can display them inline.
  const undoCorrection = async (
    transactionId: number
  ): Promise<void> => {
    const transaction = await undoTransaction(transactionId)
    replaceTransaction(transaction)
    datasetStore.replaceTransaction(transaction)
    feedbackStore.showSuccess($gettext('Corrections undone'))
  }

  // Cell highlight map for the data table: corrected cells resolve to
  // the 'corrected' semantic type via the highlight config
  const correctedCellHighlights = computed<Record<string, string[]>>(() => {
    const highlights: Record<string, string[]> = {}
    for (const txn of transactions()) {
      for (const column of CORRECTED_COLUMNS) {
        const corrected = column === 'category_id'
          ? isCategoryCorrected(txn)
          : column === 'merchant'
            ? isMerchantCorrected(txn)
            : isNoticeCorrected(txn)
        if (corrected) {
          highlights[`${txn.id}|${column}`] = ['corrected']
        }
      }
    }
    return highlights
  })

  return { saveCorrection, undoCorrection, correctedCellHighlights }
}
