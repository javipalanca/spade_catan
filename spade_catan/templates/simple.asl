// Each line is a plan:  +!goal : context <- actions.
// The first one whose context is true runs.

+!decide : forced(A) <- .play(A).
+!decide : can(roll) <- .play(roll).
+!decide : can(build_settlement) <- .play(build_settlement).
+!decide : can(build_city) <- .play(build_city).
+!decide : missing(road, 0) & can(build_road) <- .play(build_road).
+!decide : rich & can(buy_development_card) <- .play(buy_development_card).
+!decide <- .play(end_turn).

// another player offers me a trade
+!answer(P) <- .refuse.
