import { db } from "./db";
import { 
  profiles, 
  sessions, 
  alerts,
  type Profile,
  type MonitoringSession,
  type Alert,
  insertProfileSchema,
  insertSessionSchema,
  insertAlertSchema
} from "@shared/schema";
import { eq, and } from "drizzle-orm";
import { z } from "zod";

export interface IStorage {
  // Profiles
  getProfile(id: number): Promise<Profile | undefined>;
  getProfileByUserId(userId: string): Promise<Profile | undefined>;
  getProfilesByRole(role?: string, status?: string): Promise<Profile[]>;
  getEmployeesBySupervisor(supervisorId: number): Promise<Profile[]>;
  createProfile(profile: z.infer<typeof insertProfileSchema>): Promise<Profile>;
  updateProfile(id: number, profile: Partial<z.infer<typeof insertProfileSchema>>): Promise<Profile>;
  
  // Sessions — id and employeeId are varchar (string) in schema
  getSessions(employeeId?: string, status?: string): Promise<MonitoringSession[]>;
  getSession(id: string): Promise<MonitoringSession | undefined>;
  createSession(session: z.infer<typeof insertSessionSchema>): Promise<MonitoringSession>;
  updateSession(id: string, session: Partial<z.infer<typeof insertSessionSchema>>): Promise<MonitoringSession>;
  
  // Alerts — id and employeeId are varchar (string) in schema
  getAlerts(employeeId?: string, resolved?: boolean): Promise<Alert[]>;
  getAlert(id: string): Promise<Alert | undefined>;
  createAlert(alert: z.infer<typeof insertAlertSchema>): Promise<Alert>;
  resolveAlert(id: string): Promise<Alert>;
}

export class DatabaseStorage implements IStorage {
  // Profiles — id is serial (number), supervisorId is integer (number)
  async getProfile(id: number): Promise<Profile | undefined> {
    const [profile] = await db.select().from(profiles).where(eq(profiles.id, id));
    return profile;
  }

  async getProfileByUserId(userId: string): Promise<Profile | undefined> {
    const [profile] = await db.select().from(profiles).where(eq(profiles.userId, userId));
    return profile;
  }

  async getProfilesByRole(role?: string, status?: string): Promise<Profile[]> {
    let query = db.select().from(profiles);
    
    if (role && status) {
      return await query.where(and(eq(profiles.role, role), eq(profiles.status, status)));
    } else if (role) {
      return await query.where(eq(profiles.role, role));
    } else if (status) {
      return await query.where(eq(profiles.status, status));
    }
    
    return await query;
  }

  async getEmployeesBySupervisor(supervisorId: number): Promise<Profile[]> {
    return await db.select().from(profiles).where(and(
      eq(profiles.role, "employee"),
      eq(profiles.supervisorId, supervisorId)
    ));
  }

  async createProfile(profile: z.infer<typeof insertProfileSchema>): Promise<Profile> {
    const [newProfile] = await db.insert(profiles).values(profile).returning();
    return newProfile;
  }

  async updateProfile(id: number, updates: Partial<z.infer<typeof insertProfileSchema>>): Promise<Profile> {
    const [updated] = await db.update(profiles)
      .set(updates)
      .where(eq(profiles.id, id))
      .returning();
    return updated;
  }

  // Sessions — id and employeeId are varchar (string)
  async getSessions(employeeId?: string, status?: string): Promise<MonitoringSession[]> {
    let query = db.select().from(sessions);
    
    if (employeeId && status) {
      return await query.where(and(eq(sessions.employeeId, employeeId), eq(sessions.status, status)));
    } else if (employeeId) {
      return await query.where(eq(sessions.employeeId, employeeId));
    } else if (status) {
      return await query.where(eq(sessions.status, status));
    }
    
    return await query;
  }

  async getSession(id: string): Promise<MonitoringSession | undefined> {
    const [session] = await db.select().from(sessions).where(eq(sessions.id, id));
    return session;
  }

  async createSession(session: z.infer<typeof insertSessionSchema>): Promise<MonitoringSession> {
    const [newSession] = await db.insert(sessions).values(session).returning();
    return newSession;
  }

  async updateSession(id: string, updates: Partial<z.infer<typeof insertSessionSchema>>): Promise<MonitoringSession> {
    const [updated] = await db.update(sessions)
      .set(updates)
      .where(eq(sessions.id, id))
      .returning();
    return updated;
  }

  // Alerts — id and employeeId are varchar (string)
  async getAlerts(employeeId?: string, resolved?: boolean): Promise<Alert[]> {
    let query = db.select().from(alerts);
    
    if (employeeId && resolved !== undefined) {
      return await query.where(and(eq(alerts.employeeId, employeeId), eq(alerts.resolved, resolved)));
    } else if (employeeId) {
      return await query.where(eq(alerts.employeeId, employeeId));
    } else if (resolved !== undefined) {
      return await query.where(eq(alerts.resolved, resolved));
    }
    
    return await query;
  }

  async getAlert(id: string): Promise<Alert | undefined> {
    const [alert] = await db.select().from(alerts).where(eq(alerts.id, id));
    return alert;
  }

  async createAlert(alert: z.infer<typeof insertAlertSchema>): Promise<Alert> {
    const [newAlert] = await db.insert(alerts).values(alert).returning();
    return newAlert;
  }

  async resolveAlert(id: string): Promise<Alert> {
    const [updated] = await db.update(alerts)
      .set({ resolved: true })
      .where(eq(alerts.id, id))
      .returning();
    return updated;
  }
}

export const storage = new DatabaseStorage();