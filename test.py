def recall_at_k(ranks):   # ranks like [1, 2, None, 1]; None = miss
    count=0
    i=0
    for i in ranks:
        if(i!="None"):
         count=count+1
    return (count/len(ranks))

def mrr(ranks):
    count=0
    for i in ranks:
        if(i!="None"):
                count=count+0
        else:
            count=count+i
    return count/len(ranks)


def rrf(result_lists, k=60):
    """Merge several ranked lists of (source, content) into one, by RRF score."""
    scores = {}
    for results in result_lists: 
        print(results)                      # "List" column: list 1, then list 2
        for rank, item in enumerate(results, start=1): # "Item" and "Rank" columns
            print(rank)
            scores[item] = scores.get(item, 0) + 1 / (60 + rank)   # "Points added", then update the total
    return sorted(scores, key=scores.get, reverse=True)            # sort the final dict




print(rrf([["X","Y","Z"], ["Z","X"]]) )