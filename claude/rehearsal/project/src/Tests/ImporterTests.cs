using JobRunner;
using NUnit.Framework;

public class ImporterTests
{
    [Test]
    public void Imports()
    {
        var importer = new Importer();
        importer.Run(2f);
        Assert.AreEqual(6f, importer.Rows);
    }
}
