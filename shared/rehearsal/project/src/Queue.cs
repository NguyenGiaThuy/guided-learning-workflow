namespace JobRunner
{
    // Jobs that wait for a worker. Running them uses credit.
    public class Queue
    {
        public float Waiting;
        public float Credit = 100f;
        public float MaxAge = 5f;
        public float CreditPerSecond = 1f;

        public void Spend(float seconds)
        {
            // TODO(owner 2.1) The queue uses credit over time, and never has less than none.
            //   credit = credit - use per second * time of this step
            // Hint: the same idea as the speed of the importer in phase 1.
        }

        public float PriorityAt(float age)
        {
            // TODO(owner 2.2) Full priority (1) for a new job, none (0) at the maximum age and beyond.
            //   without credit there is no priority at all
            // Hint: this is often called decay. A straight line is enough here.
            return 0f;
        }
    }
}
