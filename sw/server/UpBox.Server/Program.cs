// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox Server: presents each UpBox's functions to ASCOM clients as Alpaca devices (ADR 0002).
// Listens on localhost only by default; LAN access is opt-in.

var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

app.MapGet("/", () => "UpBox Server");

app.Run();
