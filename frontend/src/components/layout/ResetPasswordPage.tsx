import { useState, type SubmitEvent } from "react";
import { authApi } from "@/api/auth";
import { describeApiError } from "@/utils/apiError";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface ResetPasswordPageProps {
    uid: string;
    token: string;
    onDone: () => void;
}

export const ResetPasswordPage = ({ uid, token, onDone }: ResetPasswordPageProps) => {
    const [password, setPassword] = useState("");
    const [repeated, setRepeated] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [doneMessage, setDoneMessage] = useState<string | null>(null);

    const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
        e.preventDefault();
        setError(null);
        if (password !== repeated) {
            setError("Hasła nie są takie same.");
            return;
        }
        setIsSubmitting(true);
        try {
            const response = await authApi.confirmPasswordReset({ uid, token, password });
            setDoneMessage(response.detail);
        } catch (err) {
            setError(describeApiError(err));
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="mx-auto w-full max-w-md py-8">
            <Card>
                <form onSubmit={handleSubmit} className="flex flex-col gap-(--card-spacing)">
                    <CardHeader>
                        <CardTitle>Ustaw nowe hasło</CardTitle>
                        <CardDescription>Wpisz nowe hasło do swojego konta.</CardDescription>
                    </CardHeader>

                    <CardContent className="space-y-4">
                        {error && (
                            <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>
                        )}
                        {doneMessage ? (
                            <div className="rounded-md bg-muted p-3 text-sm">{doneMessage}</div>
                        ) : (
                            <>
                                <div className="space-y-2">
                                    <Label htmlFor="new-password">Nowe hasło</Label>
                                    <Input
                                        id="new-password"
                                        type="password"
                                        required
                                        autoComplete="new-password"
                                        value={password}
                                        onChange={(e) => setPassword(e.target.value)}
                                    />
                                </div>
                                <div className="space-y-2">
                                    <Label htmlFor="repeat-password">Powtórz hasło</Label>
                                    <Input
                                        id="repeat-password"
                                        type="password"
                                        required
                                        autoComplete="new-password"
                                        value={repeated}
                                        onChange={(e) => setRepeated(e.target.value)}
                                    />
                                </div>
                            </>
                        )}
                    </CardContent>

                    <CardFooter className="flex-col gap-3">
                        {doneMessage ? (
                            <Button type="button" className="w-full" onClick={onDone}>
                                Przejdź do strony głównej
                            </Button>
                        ) : (
                            <>
                                <Button type="submit" className="w-full" disabled={isSubmitting}>
                                    {isSubmitting ? "Zapisywanie..." : "Zmień hasło"}
                                </Button>
                                <Button type="button" variant="ghost" className="w-full" onClick={onDone}>
                                    Anuluj
                                </Button>
                            </>
                        )}
                    </CardFooter>
                </form>
            </Card>
        </div>
    );
};
