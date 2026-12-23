using System;
using System.Collections.Generic;

namespace JobRunner
{
    // Takes jobs from a queue and does them.
    public class Worker
    {
        public float Speed = 2f;
        public float MaxWaiting = 6f;
        public float Capacity = 10f;
        public float FullCapacity = 10f;

        // Owner 1.1: the shortest queue within the limit, or null.
        public Queue FindQueue(IEnumerable<Queue> queues)
        {
            Queue best = null;
            float bestWaiting = MaxWaiting;
            foreach (Queue queue in queues)
            {
                if (queue.Waiting <= bestWaiting)
                {
                    best = queue;
                    bestWaiting = queue.Waiting;
                }
            }
            return best;
        }

        // Owner 1.2: one step of work on the queue, never more than is waiting.
        public void Drain(Queue queue, float seconds)
        {
            float done = Math.Min(Speed * seconds, queue.Waiting);
            queue.Waiting -= done;
            Capacity -= done;
        }

        public bool NeedsPause()
        {
            // TODO(owner 1.3) A worker without capacity pauses until half of its capacity is back.
            //   if the capacity is used up: it pauses
            //   if it pauses already: it goes on until it has half of FullCapacity
            // Hint: one field must remember whether it is pausing. Two limits instead of one
            // keep it from switching back and forth at every check.
            return false;
        }
    }
}
