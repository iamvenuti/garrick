# Set up remote access and sign in

You do this at the Mac, in Garrick.app, in Settings, *Remote access*. It takes about twenty minutes.

## The steps

1. **Install it.** When the row says *Not installed*, press *Ask my assistant to add it*. By hand: copy `extras/remote` of your Garrick download to `System/remote`, and delete `System/remote/tests`. That turns nothing on.
2. **Choose the address**, under *More choices*: *Through a relay*, or *Through an address I already have*.
3. **Press *Turn on*.** With an address of your own, Settings shows it beside the button: "Your assistant will use your address: https://..." The first time, Garrick fetches the service's software; that takes a few minutes and needs the internet. Settings shows one next step at a time.
4. **Copy the address** with *Copy*. It ends in `/mcp`. In your assistant, add a connector with it, and sign in.
5. **Pick the sign-in you started.** Settings lists the ones that wait, each with a number, and the sign-in page shows the same number. Then press *Show a code*.
6. **Type the six digits** on the sign-in page within five minutes. Leave *Save notes and actions in them* off for an assistant that need not write.
7. **Turn on the zones** it may work in, under [*What it may reach*](remote-reach.md). Until you do, the card says "It reaches no zone yet."

Go on with a sign-in only if you started it yourself. The number shows which row in Settings belongs to which sign-in page. It does not show who opened that page: a link that a stranger sent you opens a page with a number too, and a code made for that row works there.

## Which address do I choose?

| | What Garrick does | What you do |
|---|---|---|
| A relay (Tailscale) | Uses the relay's app on this Mac to publish the service, and reads the address back | Install the app, sign in, switch publishing on in your account. Settings names the step that is missing |
| Your own server | Listens on this Mac only, on a port your assistant can tell you | Forward an `https` address to that port. A bare number, a local name or a password in the address is refused |

- The relay's app is found in Applications, on the path, or at `/usr/local/bin/tailscale` or `/opt/homebrew/bin/tailscale`.
- When the relay refuses to publish for your user, run this once yourself: `sudo tailscale set --operator=$USER`. Garrick never runs it.
- The name of the address appears in public certificate logs. A new name means that you add the connector again.

## What if it does not work?

| You see | Do this |
|---|---|
| *Cannot be turned on* | This is a laptop copy. Turn it on at the Mac that holds your workspace |
| "Turn remote access off first. A laptop copy cannot serve it." | Turn it off before you change this computer's role |
| "The service is not running." | *Turn off*, then *Turn on* |
| "The service runs the software from before the update." | *Turn off, then on* |
| "Nothing gets in until you choose Resume." | It was paused with an older Garrick. *Resume*, or *Turn off* |
| Another missing step | Do the step it names, then *Check the address again*, under *More choices* |
| Your sign-in is not in the list | It waited more than ten minutes, or others pushed it out. Start it again in your assistant |
| "That did not come from this page" | The sign-in is closed. Start it again in your assistant |
| "Garrick could not start this sign-in" | The service log names the cause: `authorize:fetch` (the assistant's document could not be fetched), `authorize:client`, `authorize:address` or `authorize:request`. There is at most one line an hour for each kind of cause |
| The assistant says to start a new chat | You changed its reach. Start one |

The service starts when you log in, and *Login Items* lists it under Garrick. When macOS does not accept that, Settings says why, and the list shows *python3*. An update starts a running service again by itself.

## What protects the sign-in page?

The page is open to the internet, so anybody with its address can try a code.

- **A code** works once, for five minutes, only on the sign-in you picked.
- **Each sign-in request has its own five tries.** The fifth wrong code closes that one, and no other. A wrong code counts only while a code waits, and a new code gives no more tries.
- **A flood** across many sign-ins stops at 30 wrong codes in 15 minutes: after that, a sign-in with no code made for it takes none for 15 minutes. *Show a code* still works under it.
- **What a flood can still do**: push out sign-ins that wait with no code, and use up the page's calls. Behind a relay all callers count as one, so a flood of 30 calls to the sign-in page in 10 minutes closes it for everyone, you included, for up to ten minutes. Nothing connects. Wait, and start again.
- **The way back** goes only to the assistant's published address, or to this computer.
- **A stolen sign-in**: access lasts ten minutes, a renewal 30 days, and a renewal that is used twice closes the connection.

## How much may one connection ask?

60 calls a minute, 500 records a day, 128 KB for one call. Over a limit, the assistant says so in a sentence, and is served again when the time has passed. The three values are in the service's settings file, and Settings does not show them: ask your assistant. Under each connection, *Its last changes* lists five: when, what kind, which zone, saved or not. It never shows the words.
