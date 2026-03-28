import { create } from 'zustand'
import { chatApi } from '@/lib/api'

export interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  target_section?: string
  applied: boolean
  metadata_extra?: Record<string, any>
  created_at: string
}

export interface Conversation {
  id: string
  project_id: string
  title: string
  created_at: string
}

interface ChatState {
  conversations: Conversation[]
  currentConversation: Conversation | null
  messages: Message[]
  isLoading: boolean
  isSending: boolean
  sendingProjectId: string | null
  error: string | null

  fetchConversations: (projectId: string) => Promise<void>
  fetchMessages: (projectId: string, conversationId: string, silent?: boolean) => Promise<void>
  sendMessage: (projectId: string, message: string, targetSection?: string, signal?: AbortSignal) => Promise<{ bidUpdated: boolean; conversationId: string | null }>
  cancelSending: () => void
  setCurrentConversation: (conversation: Conversation | null) => void
}

let sendAbortController: AbortController | null = null

export const useChatStore = create<ChatState>((set, get) => ({
  conversations: [],
  currentConversation: null,
  messages: [],
  isLoading: false,
  isSending: false,
  sendingProjectId: null,
  error: null,

  fetchConversations: async (projectId: string) => {
    set({ isLoading: true, error: null, conversations: [], currentConversation: null, messages: [] })
    try {
      const response = await chatApi.listConversations(projectId)
      set({ conversations: response.data.items, isLoading: false })
    } catch (error: any) {
      set({ 
        error: error.response?.data?.detail || '获取对话列表失败', 
        isLoading: false 
      })
    }
  },

  fetchMessages: async (projectId: string, conversationId: string, silent = false) => {
    if (!silent) {
      set({ isLoading: true, error: null })
    } else {
      set({ error: null })
    }
    try {
      const response = await chatApi.getMessages(projectId, conversationId)
      set({ messages: response.data.items, isLoading: false })
    } catch (error: any) {
      set({ 
        error: error.response?.data?.detail || '获取消息失败', 
        isLoading: false 
      })
    }
  },

  sendMessage: async (projectId: string, message: string, targetSection?: string, signal?: AbortSignal) => {
    const { currentConversation, messages } = get()
    sendAbortController = signal ? null : new AbortController()
    set({ isSending: true, sendingProjectId: projectId, error: null })

    // 乐观更新：先添加用户消息
    const tempUserMessage: Message = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: message,
      target_section: targetSection,
      applied: false,
      created_at: new Date().toISOString(),
    }
    set({ messages: [...messages, tempUserMessage] })

    try {
      const response = await chatApi.send(
        projectId, 
        message, 
        currentConversation?.id,
        targetSection,
        signal || sendAbortController?.signal
      )

      const { conversation_id, message: assistantMessage, bid_updated } = response.data

      // 更新对话ID（如果是新对话）
      if (!currentConversation) {
        set({ currentConversation: { id: conversation_id, project_id: projectId, title: message.slice(0, 50), created_at: new Date().toISOString() } })
      }

      // 添加助手消息
      const newAssistantMessage: Message = {
        ...assistantMessage,
        created_at: assistantMessage.created_at || new Date().toISOString(),
      }

      set(state => ({
        messages: [...state.messages.filter(m => m.id !== tempUserMessage.id), {
          ...tempUserMessage,
          id: `user-${Date.now()}`,
        }, newAssistantMessage],
        isSending: false,
        sendingProjectId: null,
      }))
      return { bidUpdated: Boolean(bid_updated), conversationId: conversation_id || null }
    } catch (error: any) {
      const aborted = error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError'
      // 移除临时用户消息
      set(state => ({
        messages: state.messages.filter(m => m.id !== tempUserMessage.id),
        error: aborted ? null : error.response?.data?.detail || '发送消息失败',
        isSending: false,
        sendingProjectId: null,
      }))
      return { bidUpdated: false, conversationId: currentConversation?.id || null }
    } finally {
      sendAbortController = null
    }
  },

  cancelSending: () => {
    if (sendAbortController) {
      sendAbortController.abort()
      sendAbortController = null
    }
    set({ isSending: false, sendingProjectId: null })
  },

  setCurrentConversation: (conversation: Conversation | null) => {
    set({ currentConversation: conversation, messages: [] })
  },
}))
