import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { authApi, User, LoginCredentials, RegisterData } from "../api/auth";

interface AuthContextType {
  user: User | null;
  isLoading: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  register: (data: RegisterData) => Promise<void>;
  updateProfile: (data: FormData) => Promise<void>;
  changeUsername: (username: string, currentPassword: string) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const checkSession = async () => {
    try {
      // Pobieramy token CSRF na start, aby działały żądania POST
      await authApi.getCsrfToken();
      const userData = await authApi.getMe();
      setUser(userData);
    } catch {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    checkSession();
  }, []);

  const login = async (credentials: LoginCredentials) => {
    await authApi.login(credentials);
    const userData = await authApi.getMe();
    setUser(userData);
  };

  const register = async (data: RegisterData) => {
    await authApi.register(data);
    const userData = await authApi.getMe();
    setUser(userData);
  };

  const updateProfile = async (data: FormData) => {
    const userData = await authApi.updateProfile(data);
    setUser(userData);
  };

  const changeUsername = async (username: string, currentPassword: string) => {
    const userData = await authApi.changeUsername({ username, current_password: currentPassword });
    setUser(userData);
    return userData;
  };

  const logout = async () => {
    await authApi.logout();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, login, register, updateProfile, changeUsername, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth musi być użyty wewnątrz AuthProvider");
  }
  return context;
}