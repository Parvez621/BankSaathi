from dataclasses import dataclass

from app.schemas.session import ActionName, State


STEPS = {
    "intro": (
        "Passbook simulation. Practice a visit using a fictional passbook. Say next to start.",
        "Passbook simulation. Kalpanik passbook ke saath practice karein. Shuru karne ke liye aage bolein.",
    ),
    "practice": (
        "Simulation: imagine arriving at the passbook kiosk. Follow staff or on-screen guidance at your actual branch. Say next to see the practice result.",
        "Simulation: sochiye aap passbook kiosk par hain. Asli branch mein staff ya screen ki jankari dekhein. Practice ka natija dekhne ke liye aage bolein.",
    ),
    "result": (
        "Simulation: the practice update is shown as successful. Say next to finish, or back to practice again.",
        "Simulation: practice update safal dikhaya gaya hai. Khatam karne ke liye aage bolein, ya practice ke liye pichhe jaayein.",
    ),
    "staff_help": (
        "Simulation: the kiosk reports an error. At a real branch, ask bank staff for help. Say back to return or cancel to end.",
        "Simulation: kiosk mein error dikh raha hai. Asli branch mein bank staff se madad lein. Lautne ke liye pichhe ya khatam karne ke liye cancel bolein.",
    ),
}
PRACTICE_STEPS = ("intro", "practice", "result")
DONE_MESSAGE = (
    "The passbook simulation is complete. Ask your bank's staff for help with a real update.",
    "Passbook simulation poora hua. Asli update ke liye apne bank staff se madad lein.",
)


@dataclass(frozen=True)
class PassbookMove:
    step: str | None
    state: State


def public_step(step: str) -> str:
    return step.partition(":")[0]


def navigate(step: str, action: ActionName) -> PassbookMove | None:
    if public_step(step) == "staff_help":
        if action == "BACK":
            return PassbookMove(step.partition(":")[2], "COLLECTING")
        if action == "MACHINE_ERROR":
            return PassbookMove(step, "COLLECTING")
        return None
    index = PRACTICE_STEPS.index(step)
    if action == "MACHINE_ERROR":
        return PassbookMove(f"staff_help:{step}", "COLLECTING")
    if action == "BACK" and index:
        return PassbookMove(PRACTICE_STEPS[index - 1], "COLLECTING")
    if action == "NEXT":
        if index + 1 == len(PRACTICE_STEPS):
            return PassbookMove(None, "COMPLETED")
        return PassbookMove(PRACTICE_STEPS[index + 1], "COLLECTING")
    return None
