import { useState, type SubmitEvent } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { ApiError, type FieldErrors } from "../../utils/apiError";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../ui/tabs";
import { ForgotPasswordForm } from "./ForgotPasswordForm";


interface AuthFormProps {
    defaultTab?: "login" | "register";
}

export const AuthForm = ({ defaultTab = "login" }: AuthFormProps) => {
    const { login, register } = useAuth();

    const [generalError, setGeneralError] = useState<string | null>(null);
    const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

    const formatErrors = (err?: string[] | string): string => {
        if (!err) return "";
        return Array.isArray(err) ? err.join(" ") : err;
    };

    const [isSubmitting, setIsSubmitting] = useState(false);
    const [forgotMode, setForgotMode] = useState(false);

    // Pola rejestracji
    const [username, setUsername] = useState("");
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");

    // Pola logowania
    const [loginUsername, setLoginUsername] = useState("");
    const [loginPassword, setLoginPassword] = useState("");

    const clearErrors = () => {
        setGeneralError(null);
        setFieldErrors({});
    }

    const handleApiError = (error: unknown) => {
        if (!(error instanceof ApiError)) {
            setGeneralError("Błąd połączenia z serwerem.");
            return;
        }
        if (error.status === 400 && error.fieldErrors) {
            setFieldErrors(error.fieldErrors);
            // Login failures and some registration errors come as "detail" or "non_field_errors".
            const general = error.fieldErrors.non_field_errors ?? error.fieldErrors.detail;
            if (general) {
                setGeneralError(formatErrors(general));
            }
        } else {
            // 403, 404, 429 and server errors
            setGeneralError(error.message);
        }
    };

    const handleRegister = async (e: SubmitEvent<HTMLFormElement>) => {
        e.preventDefault();
        clearErrors();
        setIsSubmitting(true);
        try {
            await register({ username, email, password });
        } catch (error) {
            handleApiError(error);
        } finally {
            setIsSubmitting(false);
        }
    }

    const handleLogin = async (e: SubmitEvent<HTMLFormElement>) => {
        e.preventDefault();
        clearErrors();
        setIsSubmitting(true);
        try {
            await login({ username: loginUsername, password: loginPassword });
        } catch (error) {
            handleApiError(error);
        } finally {
            setIsSubmitting(false);
        }
    }

    if (forgotMode) {
        return <ForgotPasswordForm onBack={() => setForgotMode(false)} />;
    }

    return (
        <Tabs defaultValue={defaultTab} className="w-full max-w-400" onValueChange={clearErrors}>
            <TabsList className="grid w-full grid-cols-2">
                <TabsTrigger value="login">Logowanie</TabsTrigger>
                <TabsTrigger value="register">Rejestracja</TabsTrigger>
            </TabsList>

            <TabsContent value="register">
                <Card>
                    <form onSubmit={handleRegister} className="flex flex-col gap-(--card-spacing)">
                        <CardHeader>
                            <CardTitle>Załóż konto</CardTitle>
                            <CardDescription>Wypełnij formularz rejestracyjny.</CardDescription>
                        </CardHeader>

                        <CardContent className="space-y-4">
                            {/* Komunikat ogólny (np. 429 Too Many Requests, 403 CSRF, non_field_errors) */}
                            {generalError && (
                                <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">
                                    {generalError}
                                </div>
                            )}

                            <div className="space-y-2">
                                <Label htmlFor="reg-username">Nazwa użytkownika</Label>
                                <Input id="reg-username" value={username} onChange={(e) => setUsername(e.target.value)} className={fieldErrors.username ? "border-destructive" : ""} />
                                {fieldErrors.username && (
                                    <p className="text-xs text-destructive">{formatErrors(fieldErrors.username)}</p>
                                )}
                            </div>

                            <div className="space-y-2">
                                <Label htmlFor="reg-email">Email</Label>
                                <Input id="reg-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={fieldErrors.email ? "border-destructive" : ""} />
                                {fieldErrors.email && (
                                    <p className="text-xs text-destructive">{formatErrors(fieldErrors.email)}</p>
                                )}
                            </div>

                            <div className="space-y-2">
                                <Label htmlFor="reg-password">Hasło</Label>
                                <Input id="reg-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} className={fieldErrors.password ? "border-destructive" : ""} />
                                {fieldErrors.password && (
                                    <p className="text-xs text-destructive">{formatErrors(fieldErrors.password)}</p>
                                )}
                            </div>
                        </CardContent>

                        <CardFooter>
                            <Button type="submit" className="w-full" disabled={isSubmitting}>
                                {isSubmitting ? "Tworzenie konta..." : "Zarejestruj się"}
                            </Button>
                        </CardFooter>
                    </form>
                </Card>
            </TabsContent>

            <TabsContent value="login">
                <Card>
                    <form onSubmit={handleLogin} className="flex flex-col gap-(--card-spacing)">
                        <CardHeader>
                            <CardTitle>Zaloguj się</CardTitle>
                            <CardDescription>Wypełnij formularz logowania.</CardDescription>
                        </CardHeader>

                        <CardContent className="space-y-4">
                            {/* Komunikat ogólny (np. 429 Too Many Requests, 403 CSRF, non_field_errors) */}
                            {generalError && (
                                <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">
                                    {generalError}
                                </div>
                            )}

                            <div className="space-y-2">
                                <Label htmlFor="log-username">Nazwa użytkownika</Label>
                                <Input id="log-username" value={loginUsername} onChange={(e) => setLoginUsername(e.target.value)} className={fieldErrors.username ? "border-destructive" : ""} />
                                {fieldErrors.username && (
                                    <p className="text-xs text-destructive">{formatErrors(fieldErrors.username)}</p>
                                )}
                            </div>

                            <div className="space-y-2">
                                <Label htmlFor="log-password">Hasło</Label>
                                <Input id="log-password" type="password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} className={fieldErrors.password ? "border-destructive" : ""} />
                                {fieldErrors.password && (
                                    <p className="text-xs text-destructive">{formatErrors(fieldErrors.password)}</p>
                                )}
                            </div>
                        </CardContent>

                        <CardFooter className="flex-col gap-3">
                            <Button type="submit" className="w-full" disabled={isSubmitting}>
                                {isSubmitting ? "Logowanie..." : "Zaloguj się"}
                            </Button>
                            <Button type="button" variant="link" size="sm" onClick={() => setForgotMode(true)}>
                                Nie pamiętasz hasła?
                            </Button>
                        </CardFooter>
                    </form>
                </Card>
            </TabsContent>
        </Tabs>
    );
}