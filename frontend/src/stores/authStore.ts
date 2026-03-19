import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { authApi } from '@/lib/api'

interface User {
  id: string
  email: string
  nickname?: string
  avatar_url?: string
}

interface AuthState {
  user: User | null
  isAuthenticated: boolean
  isLoading: boolean
  error: string | null
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, nickname?: string) => Promise<void>
  logout: () => void
  fetchUser: () => Promise<void>
}

const resolveAuthErrorMessage = (error: any, fallback: string) => {
  const status = error?.response?.status
  const data = error?.response?.data
  const message = data?.message || data?.detail
  if (message) return message
  if (!error?.response) return '服务暂不可用，请确认后端已启动'
  if (status === 409) return '该邮箱已被注册'
  if (status === 401) return '邮箱或密码错误'
  if (status === 403) return '当前账号不可用，请联系管理员'
  return fallback
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      isAuthenticated: false,
      isLoading: false,
      error: null,

      login: async (email: string, password: string) => {
        set({ isLoading: true, error: null })
        try {
          const response = await authApi.login(email, password)
          const { access_token, refresh_token } = response.data
          
          localStorage.setItem('access_token', access_token)
          localStorage.setItem('refresh_token', refresh_token)
          
          // 获取用户信息
          const userResponse = await authApi.getMe()
          const user = userResponse.data
          
          set({ user, isAuthenticated: true, isLoading: false })
        } catch (error: any) {
          set({ 
            error: resolveAuthErrorMessage(error, '登录失败'),
            isLoading: false 
          })
          throw error
        }
      },

      register: async (email: string, password: string, nickname?: string) => {
        set({ isLoading: true, error: null })
        try {
          await authApi.register(email, password, nickname)
          // 注册成功后自动登录
          await get().login(email, password)
        } catch (error: any) {
          const msg = resolveAuthErrorMessage(error, '注册失败')
          set({ 
            error: msg, 
            isLoading: false 
          })
          throw error
        }
      },

      logout: () => {
        localStorage.removeItem('access_token')
        localStorage.removeItem('refresh_token')
        set({ user: null, isAuthenticated: false, error: null })
      },

      fetchUser: async () => {
        const token = localStorage.getItem('access_token')
        if (!token) {
          set({ isAuthenticated: false, user: null })
          return
        }

        try {
          const response = await authApi.getMe()
          set({ user: response.data, isAuthenticated: true })
        } catch (error) {
          set({ user: null, isAuthenticated: false })
          localStorage.removeItem('access_token')
          localStorage.removeItem('refresh_token')
        }
      },
    }),
    {
      name: 'auth-storage',
      partialize: (state) => ({ isAuthenticated: state.isAuthenticated }),
    }
  )
)
