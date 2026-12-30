# CertificateDigestRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**expired** | **int** |  | 
**expiring** | [**List[CertificateDigestItem]**](CertificateDigestItem.md) |  | 
**expiring_soon** | **int** |  | 
**never_checked** | **int** |  | 
**total** | **int** |  | 
**untracked_https_hosts** | [**List[UntrackedHttpsHost]**](UntrackedHttpsHost.md) |  | 
**valid** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.certificate_digest_read import CertificateDigestRead

# TODO update the JSON string below
json = "{}"
# create an instance of CertificateDigestRead from a JSON string
certificate_digest_read_instance = CertificateDigestRead.from_json(json)
# print the JSON string representation of the object
print(CertificateDigestRead.to_json())

# convert the object into a dict
certificate_digest_read_dict = certificate_digest_read_instance.to_dict()
# create an instance of CertificateDigestRead from a dict
certificate_digest_read_from_dict = CertificateDigestRead.from_dict(certificate_digest_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


