import { Task, CreateTaskRequest, Priority } from '@/types/task'
import { prisma } from './prisma'

export class TaskStorage {
  static async findMany(options: {
    where?: Record<string, unknown>
    orderBy?: Record<string, string>
  }): Promise<Task[]> {
    return await prisma.task.findMany({
      where: options.where,
      orderBy: options.orderBy
    })
  }

  static async findUnique(options: { where: { id: string } }): Promise<Task | null> {
    return await prisma.task.findUnique({
      where: options.where
    })
  }

  static async create(options: { data: CreateTaskRequest }): Promise<Task> {
    return await prisma.task.create({
      data: options.data
    })
  }

  static async update(options: { 
    where: { id: string }
    data: Record<string, unknown>
  }): Promise<Task | null> {
    try {
      return await prisma.task.update({
        where: options.where,
        data: options.data
      })
    } catch {
      return null
    }
  }

  static async delete(options: { where: { id: string } }): Promise<Task | null> {
    try {
      return await prisma.task.delete({
        where: options.where
      })
    } catch {
      return null
    }
  }
}