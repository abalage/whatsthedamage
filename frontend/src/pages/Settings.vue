<script setup lang="ts">
import { ref } from 'vue'
import { useGettext } from 'vue3-gettext'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useAsyncAction } from '../composables/useAsyncAction'
import { RecoveryCodeDisplay } from '../components/auth'

const { $gettext } = useGettext()
const router = useRouter()
const authStore = useAuthStore()

const {
  isLoading: isUpdating,
  error: updateError,
  run: runToggle
} = useAsyncAction()
const justEnabled = ref(false)
const justDisabled = ref(false)

const newUsername = ref('')
const {
  isLoading: isChangingUsername,
  error: usernameError,
  run: runChangeUsername
} = useAsyncAction()
const usernameChanged = ref(false)

const currentPassword = ref('')
const newPassword = ref('')
const {
  isLoading: isChangingPassword,
  error: passwordError,
  run: runChangePassword
} = useAsyncAction()
const passwordChanged = ref(false)

const recoveryPassword = ref('')
const {
  isLoading: isRegenerating,
  error: recoveryError,
  run: runRegenerateRecovery
} = useAsyncAction()
const newRecoveryCode = ref<string | undefined>(undefined)
const showNewRecoveryCode = ref(false)
const recoveryCodeRegenerated = ref(false)

/**
 *
 */
async function handleRegenerateRecoveryCode(): Promise<void> {
  recoveryCodeRegenerated.value = false
  showNewRecoveryCode.value = false
  try {
    const code = await runRegenerateRecovery(() =>
      authStore.regenerateUserRecoveryCode(recoveryPassword.value)
    )
    recoveryPassword.value = ''
    newRecoveryCode.value = code
    showNewRecoveryCode.value = true
  } catch {
    // The error shows via recoveryError
  }
}

/**
 *
 */
function handleRecoveryCodeDone(): void {
  showNewRecoveryCode.value = false
  newRecoveryCode.value = undefined
  recoveryCodeRegenerated.value = true
}

const {
  isLoading: isExporting,
  error: exportError,
  run: runExport
} = useAsyncAction()

const deletePassword = ref('')
const revokeSharedCorrections = ref(false)
const {
  isLoading: isDeleting,
  error: deleteError,
  run: runDeleteAccount
} = useAsyncAction()

/**
 *
 * @param event - The change event from the opt-in sharing toggle
 */
async function handleToggle(event: Event): Promise<void> {
  const target = event.target as HTMLInputElement
  const newValue = target.checked
  justEnabled.value = false
  justDisabled.value = false
  try {
    await runToggle(() => authStore.setOptInSharing(newValue))
    justEnabled.value = newValue
    justDisabled.value = !newValue
  } catch {
    // Rejected state is restored; the error shows via updateError
    target.checked = !newValue
  }
}

/**
 *
 */
async function handleChangeUsername(): Promise<void> {
  const trimmed = newUsername.value.trim()
  if (trimmed.length === 0 || trimmed === authStore.user?.username) {
    return
  }
  usernameChanged.value = false
  try {
    await runChangeUsername(() => authStore.changeUsername(trimmed))
    newUsername.value = ''
    usernameChanged.value = true
  } catch {
    // The error shows via usernameError
  }
}

/**
 *
 */
async function handleChangePassword(): Promise<void> {
  passwordChanged.value = false
  try {
    await runChangePassword(() =>
      authStore.changeUserPassword(currentPassword.value, newPassword.value)
    )
    currentPassword.value = ''
    newPassword.value = ''
    passwordChanged.value = true
  } catch {
    // The error shows via passwordError
  }
}

/**
 *
 */
async function handleExport(): Promise<void> {
  try {
    await runExport(async () => {
      const data = await authStore.exportData()
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: 'application/json'
      })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'whatsthedamage-export.json'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(url)
    })
  } catch {
    // The error shows via exportError
  }
}

/**
 *
 */
async function handleDeleteAccount(): Promise<void> {
  try {
    await runDeleteAccount(() =>
      authStore.requestAccountDeletion(
        deletePassword.value,
        revokeSharedCorrections.value
      )
    )
    deletePassword.value = ''
    await router.push({ name: 'login' })
  } catch {
    // The error shows via deleteError
  }
}
</script>

<template>
  <div class="container">
    <h1>{{ $gettext('Settings') }}</h1>

    <h2>{{ $gettext('Your account') }}</h2>

    <form class="mb-3" data-testid="username-form" @submit.prevent="handleChangeUsername">
      <div class="mb-3">
        <label class="form-label" for="newUsername">
          {{ $gettext('Username') }}
        </label>
        <input
          id="newUsername"
          v-model="newUsername"
          class="form-control"
          type="text"
          :placeholder="authStore.user?.username"
          autocomplete="username"
          :disabled="isChangingUsername"
          maxlength="255"
        >
      </div>
      <button
        type="submit"
        class="btn btn-secondary"
        :disabled="
          isChangingUsername
            || newUsername.trim().length === 0
            || newUsername.trim() === authStore.user?.username
        "
      >
        {{ $gettext('Change username') }}
      </button>
    </form>

    <div v-if="usernameChanged" class="alert alert-success" role="status">
      {{ $gettext('Your username has been updated.') }}
    </div>
    <div v-if="usernameError" class="alert alert-danger" role="alert">
      {{ $gettext('Failed to change the username:') }} {{ usernameError }}
    </div>

    <form class="mb-3" data-testid="password-form" @submit.prevent="handleChangePassword">
      <div class="mb-3">
        <label class="form-label" for="currentPassword">
          {{ $gettext('Current password') }}
        </label>
        <input
          id="currentPassword"
          v-model="currentPassword"
          class="form-control"
          type="password"
          autocomplete="current-password"
          :disabled="isChangingPassword"
          required
        >
      </div>
      <div class="mb-3">
        <label class="form-label" for="newPassword">
          {{ $gettext('New password (minimum 12 characters)') }}
        </label>
        <input
          id="newPassword"
          v-model="newPassword"
          class="form-control"
          type="password"
          autocomplete="new-password"
          minlength="12"
          :disabled="isChangingPassword"
          required
        >
      </div>
      <button
        type="submit"
        class="btn btn-secondary"
        :disabled="
          isChangingPassword
            || currentPassword.length === 0
            || newPassword.length < 12
        "
      >
        {{ $gettext('Change password') }}
      </button>
    </form>

    <p>{{ $gettext('Changing your password logs out all other devices. You stay logged in on this device.') }}</p>

    <div v-if="passwordChanged" class="alert alert-success" role="status">
      {{ $gettext('Your password has been changed.') }}
    </div>
    <div v-if="passwordError" class="alert alert-danger" role="alert">
      {{ $gettext('Failed to change the password:') }} {{ passwordError }}
    </div>

    <h2 class="mt-5">{{ $gettext('Recovery code') }}</h2>

    <template v-if="!showNewRecoveryCode">
      <p>{{ $gettext('Generate a new recovery code if you have lost yours. The old code stops working immediately, and all other sessions are logged out.') }}</p>

      <form class="mb-3" data-testid="recovery-code-form" @submit.prevent="handleRegenerateRecoveryCode">
        <div class="mb-3">
          <label class="form-label" for="recoveryPassword">
            {{ $gettext('Confirm with your password') }}
          </label>
          <input
            id="recoveryPassword"
            v-model="recoveryPassword"
            class="form-control"
            type="password"
            autocomplete="current-password"
            :disabled="isRegenerating"
            required
          >
        </div>
        <button
          type="submit"
          class="btn btn-secondary"
          :disabled="isRegenerating || recoveryPassword.length === 0"
        >
          {{ $gettext('Generate new recovery code') }}
        </button>
      </form>

      <div v-if="recoveryCodeRegenerated" class="alert alert-success" role="status">
        {{ $gettext('Your recovery code has been regenerated. The old code no longer works.') }}
      </div>
      <div v-if="recoveryError" class="alert alert-danger" role="alert">
        {{ $gettext('Failed to regenerate the recovery code:') }} {{ recoveryError }}
      </div>
    </template>

    <template v-else-if="newRecoveryCode">
      <RecoveryCodeDisplay
        :recovery-code="newRecoveryCode"
        :title="$gettext('New Recovery Code Generated')"
        :instructions="$gettext('Your old recovery code no longer works. Save the new one now.')"
        :warning-text="$gettext('This new recovery code is displayed only once. You will not be able to see it again.')"
        :acknowledge-label="$gettext('I have saved my new recovery code in a secure location')"
        :continue-label="$gettext('Done')"
        :show-back-link="false"
        @continue="handleRecoveryCodeDone"
      />
    </template>

    <h2 class="mt-5">{{ $gettext('Your data') }}</h2>

    <p>{{ $gettext('Download a copy of all personal data stored about you: your account details, processing results, transactions, and corrections, in a machine-readable JSON document.') }}</p>

    <button type="button" class="btn btn-secondary mb-3" :disabled="isExporting" @click="handleExport">
      {{ $gettext('Download my data') }}
    </button>

    <div v-if="exportError" class="alert alert-danger" role="alert">
      {{ $gettext('Failed to export your data:') }} {{ exportError }}
    </div>

    <h2 class="mt-5">{{ $gettext('Share corrections') }}</h2>

    <div class="form-check form-switch mb-3">
      <input
        id="optInSharingSwitch"
        class="form-check-input"
        type="checkbox"
        role="switch"
        :checked="authStore.user?.opt_in_sharing ?? false"
        :disabled="isUpdating"
        @change="handleToggle"
      >
      <label class="form-check-label" for="optInSharingSwitch">
        {{ $gettext('Contribute my corrections to improve future categorization') }}
      </label>
    </div>

    <p>{{ $gettext('When enabled, the merchant names and categories of your corrections are shared anonymously to help improve future categorization for everyone.') }}</p>
    <p>{{ $gettext('Shared corrections contain no amounts, dates, or user information. You can change this setting at any time.') }}</p>

    <div class="alert alert-warning" role="alert">
      {{ $gettext('Shared corrections are anonymized and retained even if you turn sharing off or delete your account. You can ask for their removal when you request account deletion.') }}
    </div>

    <div v-if="justEnabled" class="alert alert-success" role="status">
      {{ $gettext('Sharing is enabled. Your future corrections will be contributed.') }}
    </div>
    <div v-if="justDisabled" class="alert alert-success" role="status">
      {{ $gettext('Sharing is disabled. This takes effect immediately for future corrections. Previously shared corrections remain anonymized; you can ask for their removal when you request account deletion.') }}
    </div>
    <div v-if="updateError" class="alert alert-danger" role="alert">
      {{ $gettext('Failed to update the sharing preference:') }} {{ updateError }}
    </div>

    <h2 class="mt-5">{{ $gettext('Delete account') }}</h2>

    <p>{{ $gettext('Scheduling deletion logs you out everywhere. Your account and all of your transactions and corrections are deleted after a 7-day grace period.') }}</p>
    <p>{{ $gettext('If you log in again before the grace period ends, the deletion is canceled and nothing is lost.') }}</p>

    <form class="mb-3" data-testid="delete-account-form" @submit.prevent="handleDeleteAccount">
      <div class="mb-3">
        <label class="form-label" for="deleteAccountPassword">
          {{ $gettext('Confirm with your password') }}
        </label>
        <input
          id="deleteAccountPassword"
          v-model="deletePassword"
          class="form-control"
          type="password"
          autocomplete="current-password"
          :disabled="isDeleting"
          required
        >
      </div>
      <div class="form-check mb-3">
        <input
          id="revokeSharedCorrections"
          v-model="revokeSharedCorrections"
          class="form-check-input"
          type="checkbox"
          :disabled="isDeleting"
        >
        <label class="form-check-label" for="revokeSharedCorrections">
          {{ $gettext('Also remove the anonymized corrections I shared') }}
        </label>
      </div>
      <button
        type="submit"
        class="btn btn-danger"
        :disabled="isDeleting || deletePassword.length === 0"
      >
        {{ $gettext('Schedule my account for deletion') }}
      </button>
    </form>

    <div v-if="revokeSharedCorrections" class="alert alert-warning" role="alert">
      {{ $gettext('Machine learning models already trained on your shared corrections cannot be changed. New models reflect the absence of withdrawn data once they are made available and older models are deprecated.') }}
    </div>

    <div v-if="deleteError" class="alert alert-danger" role="alert">
      {{ $gettext('Failed to schedule the account deletion:') }} {{ deleteError }}
    </div>
  </div>
</template>
