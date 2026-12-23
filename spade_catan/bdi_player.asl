// A Catan player. Python perceives the game before each decision:
//
//   can(A)          the action A is legal now
//   forced(A)       and there is no other
//   missing(G, N)   N cards are missing to build G (only what can be built)
//   useful(A, G)    the action A brings me closer to G
//   market(open)    I may ask the other players
//   tradeable(G)    I have a card to spare for one that G needs
//   robbed          the robber is on my land
//   rich            more than 7 cards: the next 7 takes half of them
//   leader(P)       P is about to win
//
// and answers with .play(A), .negotiate(G), .accept, .counter or .refuse.

// What each thing is worth, in halves of a card.
worth(settlement, 5).
worth(city, 4).
worth(road, 2).
worth(development_card, 0).

builds(settlement, build_settlement).
builds(city, build_city).
builds(road, build_road).
builds(development_card, buy_development_card).

// The desires, and the best of them.
regret(G, R) :- missing(G, N) & worth(G, W) & R = 2 * N - W.
best(G) :- regret(G, R) & not (regret(H, S) & S < R).

// ----- My move -----
+!decide : forced(A) <- .play(A).
+!decide : can(roll) & robbed & can(play_knight_card) <- .play(play_knight_card).
+!decide : can(roll) <- .play(roll).
+!decide <- !deliberate; !pursue.

// Commitment: I keep my intention while it is possible, unless I can already build
// something else.
+!deliberate : committed(G) & missing(G, _) & not (missing(H, 0) & H \== G) <- true.
+!deliberate : best(G) <- -+committed(G).
+!deliberate <- -committed(_).

// Means to an end.
+!pursue : committed(G) & missing(G, 0) & builds(G, A) & can(A)
    <- -committed(G); .play(A).
+!pursue : committed(G) & useful(play_year_of_plenty, G) <- .play(play_year_of_plenty).
+!pursue : committed(G) & useful(play_monopoly, G) <- .play(play_monopoly).
+!pursue : committed(G) & useful(play_road_building, G) <- .play(play_road_building).
+!pursue : committed(G) & market(open) & tradeable(G) <- .negotiate(G).
+!pursue : committed(G) & useful(maritime_trade, G) <- .play(maritime_trade).
+!pursue : can(play_knight_card) <- .play(play_knight_card).
+!pursue : rich & can(buy_development_card) <- .play(buy_development_card).
+!pursue <- .play(end_turn).

// ----- Somebody offers me a trade -----
//   gains(accept, G), gains(counter, G): it brings me closer to G, as it is or if they
//   pay with what I need.
+!answer(P) : leader(P) <- .refuse.
+!answer(_) <- !deliberate; !weigh.

+!weigh : committed(G) & gains(accept, G) <- .accept.
+!weigh : committed(G) & gains(counter, G) <- .counter.
+!weigh <- .refuse.
