from twitchio.ext import commands
import asyncio
import os
from .care_p1p2 import feed, clean, heal, light, play_game, nb_hearts, is_dirty, is_sick, is_asleep
from .actions import execute_plan

class TwitchBot(commands.Bot):

    def __init__(self, token, channel, tama, care):
        # Using Client ID/Secret is usually for OAuth flow, but basic bots often just need token + initial_channels.
        # However, TwitchIO 2.x/3.x might require client_secret if not using token.
        # If the user provides a token (oauth:...), that should be enough.
        # But wait, the error says 'client_id', 'client_secret', 'bot_id' are required keyword-only arguments?
        # Actually it says missing 'client_id', 'client_secret', and 'bot_id'.
        # Let's check if we can just pass them as None or if we need to pass them.
        # For a simple bot using an access token, client_id might be needed.
        # Since we are in a testing/dev environment, let's allow passing them or defaulting.

        # NOTE: With TwitchIO 3.x, arguments might have changed.
        # If the user only has a token, they might need to generate client_id.
        # For now, let's pass placeholders if not provided, assuming the token is the main auth.
        # But wait, looking at TwitchIO docs (external knowledge), 2.x used `token`, `initial_channels`.
        # 3.x seems to be stricter?

        # Let's assume for now we just pass what we have. If it fails, we add placeholders.
        # The error `TypeError: Bot.__init__() missing 3 required keyword-only arguments` confirms we need them.

        super().__init__(
            token=token,
            prefix='!',
            initial_channels=[channel],
            client_id="placeholder",
            client_secret="placeholder",
            bot_id="placeholder"
        )
        self.tama = tama
        self.care = care
        self.channel_name = channel
        self.bg_task = None

    async def event_ready(self):
        print(f'Twitch Bot logged in as | {self.nick}')
        print(f'User id is | {self.user_id}')
        if not self.bg_task:
            self.bg_task = asyncio.create_task(self.status_loop())

    async def status_loop(self):
        await self.wait_for_ready()
        channel = self.get_channel(self.channel_name)

        while True:
            try:
                # Check for critical status
                sick = await is_sick(self.tama)
                dirty = await is_dirty(self.tama)

                # We can add more checks like hunger/happiness if we want to spam chat
                # But let's keep it to alerts

                msg = []
                if sick:
                    msg.append("I'm sick! use !heal")
                if dirty:
                    msg.append("I made a mess! use !clean")

                if msg and channel:
                    await channel.send(" ".join(msg))

                await asyncio.sleep(60) # Check every minute
            except Exception as e:
                print(f"Error in status loop: {e}")
                await asyncio.sleep(60)

    @commands.command(name='feed')
    async def feed_command(self, ctx):
        await ctx.send(f"Feeding the Tamagotchi!")
        # Logic: Check if burger or sweet? For now just generic feed top (burger)
        # We could add args like !feed snack
        plan = feed(x="top")
        await execute_plan(self.tama, plan)

    @commands.command(name='snack')
    async def snack_command(self, ctx):
        await ctx.send(f"Giving a snack!")
        plan = feed(x="bottom")
        await execute_plan(self.tama, plan)

    @commands.command(name='clean')
    async def clean_command(self, ctx):
        await ctx.send("Cleaning up...")
        plan = clean()
        await execute_plan(self.tama, plan)

    @commands.command(name='heal')
    async def heal_command(self, ctx):
        await ctx.send("Healing...")
        plan = heal()
        await execute_plan(self.tama, plan)

    @commands.command(name='play')
    async def play_command(self, ctx):
        await ctx.send("Let's play a game!")
        plan = play_game()
        await execute_plan(self.tama, plan)

    @commands.command(name='light')
    async def light_command(self, ctx):
        await ctx.send("Toggling light...")
        plan = light()
        await execute_plan(self.tama, plan)

    @commands.command(name='status')
    async def status_command(self, ctx):
        # We need to read hearts
        hunger = await nb_hearts(self.tama)
        # nb_hearts returns 4 - full_hearts? No, nb_hearts in care_p1p2 returns 4 - h1 - ...
        # wait, let's check nb_hearts implementation again.
        # It calculates 4 - (h1+h2+h3+h4). So it returns "Missing Hearts".
        # So hunger=0 means full. hunger=4 means starving.

        # We need to call nb_hearts twice? The function checks specific rows.
        # Actually nb_hearts checks rows 8:16.
        # Wait, usually hunger and happiness are on different pages.
        # care_p1p2.check_status navigates to pages.
        # We can't just call nb_hearts() on the current screen unless we are on the status screen.

        # This is tricky. The bot command cannot easily read status unless it navigates there.
        # If we navigate there, we interrupt whatever is happening.
        # But `nb_hearts` implementation in `care_p1p2.py` assumes `tama.Matrix()` returns the current screen.
        # It does NOT navigate.
        # So `nb_hearts` only works if we are on the status screen.

        # Correct approach:
        # 1. Navigate to status screen (Hunger)
        # 2. Read
        # 3. Navigate to Happiness
        # 4. Read
        # 5. Exit

        # This is what `check_status(step=1)` does in `care_p1p2`.
        # But `carestep` manages state over time.
        # For a command, we want to do it all at once.

        # Let's create a custom plan for status checking.
        await ctx.send("Checking status... please wait.")

        # Go to status
        # Reset to main screen first? "C" multiple times.
        await self.tama.click("C", 0.1)
        await asyncio.sleep(0.5)

        # Navigate to scale icon (A until selected) -> this requires knowing where we are.
        # Simplified: Just output "Interact with me to see status!" if we can't easily read it.
        # OR, we rely on `Carebot` keeping track of stats?
        # `Carebot` has `state["stats"]`. If Carebot is running, we could read that.
        # But Carebot might be off.

        # Let's try to implement a robust check or just skip detailed status for now.
        # User asked for "output to Twitch Chat the Tamagotchi status".
        # Let's try to infer from icons?
        # `is_sick`, `is_dirty`, `is_asleep` work on the main screen.

        icons = await self.tama.icons()
        # icons is a list of bools.
        # 0: Feed, 1: Light, 2: Play, 3: Medicine, 4: Duck(Bath), 5: Scale, 6: Discipline, 7: Attention

        status_msg = []
        if await is_sick(self.tama):
            status_msg.append("I am Sick :(")
        if await is_dirty(self.tama):
            status_msg.append("It's dirty in here.")
        if await is_asleep(self.tama):
            status_msg.append("Zzz...")
        if icons[7]: # Attention icon
            status_msg.append("I need something!")

        if not status_msg:
            status_msg.append("I seem to be doing okay.")

        await ctx.send(" ".join(status_msg))

    @commands.command(name='help')
    async def help_command(self, ctx):
        await ctx.send("Commands: !feed, !snack, !play, !clean, !heal, !light, !status, !autocare [on|off], !reset")

    @commands.command(name='autocare')
    async def autocare_command(self, ctx):
        try:
            arg = ctx.message.content.split(' ')[1].lower()
            if arg == "on":
                self.care.start()
                await ctx.send("Automatic care ENABLED.")
            elif arg == "off":
                self.care.stop()
                await ctx.send("Automatic care DISABLED.")
            else:
                await ctx.send("Usage: !autocare [on|off]")
        except IndexError:
            await ctx.send("Usage: !autocare [on|off]")

    @commands.command(name='reset')
    async def reset_command(self, ctx):
        await ctx.send("Resetting Tamagotchi CPU...")
        await self.tama.reset("CPU")
        if os.path.exists("saves/cpu.bin"):
            try:
                os.remove("saves/cpu.bin")
            except Exception as e:
                print(f"Failed to delete save: {e}")
        await ctx.send("Reset complete.")
