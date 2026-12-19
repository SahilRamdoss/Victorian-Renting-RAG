export const LOGIN_PATH = "/auth"

type RouterLike = {
    push: (href: string) => void
    refresh: () => void
}

export async function requestLogout() {
    try {
        await fetch("/api/logout", { method: "POST" })
    } catch (err) {
        console.error(err instanceof Error ? err.message : "Could not logout")
    }
}


export async function sessionExpired(router: RouterLike) {
    await requestLogout()
    router.push(LOGIN_PATH)
    router.refresh()
}