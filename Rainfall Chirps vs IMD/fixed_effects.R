# Remove group means by alternating projections and cluster scores at state level.
index <- function(x) match(x, unique(x))
demean <- function(m, g) m - (rowsum(m, g) / tabulate(g))[g, , drop = FALSE]
outcomes <- c("ln_count", "ln_value")
estimate <- function(sample, description, terms, state_level = FALSE, yoy = FALSE, strata = NULL) {
  sample <- sample[complete.cases(sample[, ..terms])]
  stopifnot(uniqueN(sample$state) > 1, all(sample[, .N, by = id]$N == uniqueN(sample$t)))
  g1 <- index(interaction(sample$id, sample$quarter, drop = TRUE))
  strata <- if (is.null(strata)) sample$state else sample[[strata]]
  state_time <- if (state_level) sample$t else interaction(strata, sample$t, drop = TRUE)
  g2 <- index(state_time)
  cl <- index(sample$state)
  variables <- c(terms, if (yoy) paste0(outcomes, "_yoy") else outcomes)
  mat <- as.matrix(sample[, ..variables])
  stopifnot(all(is.finite(mat)))
  for (iteration in seq_len(200)) {
    next_mat <- demean(demean(mat, g1), g2)
    error <- max(abs(mat - next_mat))
    mat <- next_mat
    if (error < 1e-11) break
  }
  stopifnot(error < 1e-11, max(abs(rowsum(mat, g1))) < 1e-7,
            max(abs(rowsum(mat, g2))) < 1e-7)
  X <- mat[, terms, drop = FALSE]
  inv <- solve(crossprod(X))
  overlap <- if (state_level) uniqueN(sample$quarter) else uniqueN(interaction(strata, sample$quarter, drop = TRUE))
  rank_fe <- max(g1) + max(g2) - overlap
  n <- nrow(X)
  clusters <- max(cl)
  rbindlist(lapply(seq_along(outcomes), function(i) {
    y <- mat[, variables[length(terms) + i]]
    fit <- lm.fit(X, y)
    b <- fit$coefficients
    scores <- rowsum(X * fit$residuals, cl)
    vcov <- inv %*% crossprod(scores) %*% inv
    se <- sqrt(diag(vcov) * (clusters / (clusters - 1)) *
                 (n - 1) / (n - rank_fe - ncol(X)))
    critical <- qt(0.975, clusters - 1)
    data.table(model = description, outcome = outcomes[i], term = terms,
               n = n, geographies = uniqueN(sample$id), states = clusters,
               beta = unname(b), se = se, p = 2 * pt(-abs(b / se), clusters - 1),
               pct = 100 * expm1(b), low = 100 * expm1(b - critical * se),
               high = 100 * expm1(b + critical * se))
  }))
}
