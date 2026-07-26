import { sql } from "drizzle-orm";
import { index, jsonb, pgTable, text, serial, integer, boolean, timestamp, varchar } from "drizzle-orm/pg-core";
import { createInsertSchema } from "drizzle-zod";
import { z } from "zod";

// User storage table.
// (IMPORTANT) This table is mandatory for Replit Auth, don't drop it.
export const users = pgTable("users", {
  id: varchar("id").primaryKey().default(sql`gen_random_uuid()`),
  email: varchar("email").unique(),
  firstName: varchar("first_name"),
  lastName: varchar("last_name"),
  profileImageUrl: varchar("profile_image_url"),
  createdAt: timestamp("created_at").defaultNow(),
  updatedAt: timestamp("updated_at").defaultNow(),
});

// Session storage table.
// (IMPORTANT) This table is mandatory for Replit Auth, don't drop it.
export const sessionsTable = pgTable(
  "sessions",
  {
    sid: varchar("sid").primaryKey(),
    sess: jsonb("sess").notNull(),
    expire: timestamp("expire").notNull(),
  },
  (table) => [index("IDX_session_expire").on(table.expire)]
);

export const profiles = pgTable("profiles", {
  id: serial("id").primaryKey(),
  userId: text("user_id").notNull(), // links to Replit Auth users.id
  role: text("role").notNull().default("employee"), // admin, supervisor, employee
  supervisorId: integer("supervisor_id"),
  status: text("status").notNull().default("pending"), // pending, approved, rejected
  isOnline: boolean("is_online").default(false),
  currentEmotion: text("current_emotion").default("neutral"),
  riskLevel: text("risk_level").default("low"),
  cameraEnabled: boolean("camera_enabled").default(false),
  micEnabled: boolean("mic_enabled").default(false),
});

export const sessions = pgTable("monitoring_sessions", {
  id: varchar("id").primaryKey(), // Changed to string to match backend
  employeeId: varchar("employee_id").notNull(), // Changed to string to match backend
  startTime: timestamp("start_time").defaultNow(),
  endTime: timestamp("end_time"),
  status: text("status").notNull().default("active"),
});

export const alerts = pgTable("alerts", {
  id: varchar("id").primaryKey(), // Changed to string to match backend
  employeeId: varchar("employee_id").notNull(), // Changed to string to match backend
  type: text("type").notNull(),
  message: text("message").notNull(),
  timestamp: timestamp("timestamp").defaultNow(),
  resolved: boolean("resolved").default(false),
});

export const insertProfileSchema = createInsertSchema(profiles);
export const insertSessionSchema = createInsertSchema(sessions);
export const insertAlertSchema = createInsertSchema(alerts);

export type Profile = typeof profiles.$inferSelect;
export type MonitoringSession = typeof sessions.$inferSelect;
export type Alert = typeof alerts.$inferSelect;
