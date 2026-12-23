namespace JobRunner
{
    // Reads jobs from a file. Written in phase 1.
    public class Importer
    {
        public float Rows;
        public float RowsPerSecond = 3f;

        // Owner 1.1: the speed counts per second, so it does not matter how often this is called.
        public void Run(float seconds)
        {
            Rows += RowsPerSecond * seconds;
        }
    }
}
