export enum UserRole {
    ADMIN = 'admin',
    SUPERVISOR = 'supervisor',
    EMPLOYEE = 'employee',
}

export interface User {
    id: string;
    email: string;
    name?: string;
    profileImageUrl?: string;
    profile_image_url?: string;
    firstName?: string;
    lastName?: string;
    role: UserRole;
    is_approved: boolean;
  company_id?: string | null;
  is_system_admin?: boolean;
    supervisor_id?: string;
    status?: 'pending' | 'approved' | 'rejected';
    isOnline?: boolean;
    riskLevel?: 'low' | 'medium' | 'high';
    currentEmotion?: string;
    cameraEnabled?: boolean;
    micEnabled?: boolean;
    userId?: string;
    claims?: {
        sub?: string;
        [key: string]: any;
    };
}

export interface AuthResponse {
    token: string;
    user: User;
}
