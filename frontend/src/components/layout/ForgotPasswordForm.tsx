import { useState, type SubmitEvent } from "react";
import { authApi } from "@/api/auth";
import { describeApiError } from "@/utils/apiError";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface ForgotPasswordFormProps {
    onBack: () => void;
}

export const ForgotPasswordForm = ({ onBack }: ForgotPasswordFormProps) => {
    const [email, setEmail] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [sentMessage, setSentMessage] = useState<string | null>(null);

    const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
        e.preventDefault();
        setError(null);
        setIsSubmitting(true);
        try {
            const response = await authApi.requestPasswordReset(email);
            setSentMessage(response.detail);
        } catch (err) {
            setError(describeApiError(err));
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <Card>
            <form onSubmit={handleSubmit} className="flex flex-col gap-(--card-spacing)">
                <CardHeader>
                    <CardTitle>Reset hasła</CardTitle>
                    <CardDescription>
                        Podaj adres e-mail konta. Wyślemy na niego link do ustawienia nowego hasła.
                    </CardDescription>
                </CardHeader>

                <CardContent className="space-y-4">
                    {error && (
                        <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>
                    )}
                    {sentMessage ? (
                        <div className="rounded-md bg-muted p-3 text-sm">{sentMessage}</div>
                    ) : (
                        <div className="space-y-2">
                            <Label htmlFor="reset-email">Email</Label>
                            <Input
                                id="reset-email"
                                type="email"
                                required
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                            />
                        </div>
                    )}
                </CardContent>

                <CardFooter className="flex-col gap-3">
                    {!sentMessage && (
                        <Button type="submit" className="w-full" disabled={isSubmitting}>
                            {isSubmitting ? "Wysyłanie..." : "Wyślij link"}
                        </Button>
                    )}
                    <Button type="button" variant="ghost" className="w-full" onClick={onBack}>
                        Wróć do logowania
                    </Button>
                </CardFooter>
            </form>
        </Card>
    );
};
