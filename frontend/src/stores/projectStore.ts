import { create } from 'zustand'
import { projectApi } from '@/lib/api'

export interface Project {
  id: string
  name: string
  description?: string
  status: 'draft' | 'analyzing' | 'analyzed' | 'generating' | 'completed'
  tender_name?: string
  tender_deadline?: string
  budget_amount?: number
  industry?: string
  created_at: string
  updated_at: string
  documents_count?: number
  bid_versions_count?: number
  analysis_status?: string
}

interface ProjectState {
  projects: Project[]
  currentProject: Project | null
  total: number
  isLoading: boolean
  error: string | null
  
  fetchProjects: (page?: number, pageSize?: number) => Promise<void>
  fetchProject: (id: string) => Promise<void>
  createProject: (name: string, description?: string) => Promise<Project>
  updateProject: (id: string, data: { name?: string; description?: string }) => Promise<void>
  deleteProject: (id: string) => Promise<void>
  setCurrentProject: (project: Project | null) => void
}

export const useProjectStore = create<ProjectState>((set) => ({
  projects: [],
  currentProject: null,
  total: 0,
  isLoading: false,
  error: null,

  fetchProjects: async (page = 1, pageSize = 20) => {
    set({ isLoading: true, error: null })
    try {
      const response = await projectApi.list(page, pageSize)
      set({ 
        projects: response.data.items, 
        total: response.data.total,
        isLoading: false 
      })
    } catch (error: any) {
      set({ 
        error: error.response?.data?.detail || '获取项目列表失败', 
        isLoading: false 
      })
    }
  },

  fetchProject: async (id: string) => {
    set({ isLoading: true, error: null })
    try {
      const response = await projectApi.get(id)
      set({ currentProject: response.data, isLoading: false })
    } catch (error: any) {
      set({ 
        currentProject: null,
        error: error.response?.data?.detail || '获取项目详情失败', 
        isLoading: false 
      })
    }
  },

  createProject: async (name: string, description?: string) => {
    set({ isLoading: true, error: null })
    try {
      const response = await projectApi.create({ name, description })
      const newProject = response.data
      set(state => ({ 
        projects: [newProject, ...state.projects],
        isLoading: false 
      }))
      return newProject
    } catch (error: any) {
      set({ 
        error: error.response?.data?.detail || '创建项目失败', 
        isLoading: false 
      })
      throw error
    }
  },

  updateProject: async (id: string, data: { name?: string; description?: string }) => {
    set({ isLoading: true, error: null })
    try {
      const response = await projectApi.update(id, data)
      const updatedProject = response.data
      set(state => ({
        projects: state.projects.map(p => p.id === id ? updatedProject : p),
        currentProject: state.currentProject?.id === id ? updatedProject : state.currentProject,
        isLoading: false
      }))
    } catch (error: any) {
      set({ 
        error: error.response?.data?.detail || '更新项目失败', 
        isLoading: false 
      })
      throw error
    }
  },

  deleteProject: async (id: string) => {
    set({ isLoading: true, error: null })
    try {
      await projectApi.delete(id)
      set(state => ({
        projects: state.projects.filter(p => p.id !== id),
        currentProject: state.currentProject?.id === id ? null : state.currentProject,
        isLoading: false
      }))
    } catch (error: any) {
      set({ 
        error: error.response?.data?.detail || '删除项目失败', 
        isLoading: false 
      })
      throw error
    }
  },

  setCurrentProject: (project: Project | null) => {
    set({ currentProject: project })
  },
}))
